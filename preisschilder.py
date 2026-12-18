#!/usr/bin/env python3
"""Preisschilder aus Terra-Rechnungen (PDF) erzeugen.

Aufruf:
    ./preisschilder.sh Rechnung_RG26155156.pdf [weitere.pdf ...] [-o ausgabe.pdf]

Regeln (aus der bisherigen Numbers-Tabelle übernommen):
  * Nur gelieferte Artikel mit MwSt-Code 7 oder 19. Pfand (P7/P19), Pfand-
    Gutschriften, Kalender & Co. sowie "nicht lieferbare" Artikel werden übersprungen.
  * Netto = Einzelpreis der Rechnung (bezieht sich auf die Einheit des Gebindes).
    Bei Gebinde "KI" (Kiste) und einer Stückzahl im Namen ("12 St", "18-20 St")
    wird durch die (minimale) Stückzahl geteilt. Steht sonst ein Gewicht über 1 kg im
    Namen ("Olivenmix in Öl 4,55kg", Gebinde 1 GL), wird durch dieses Gewicht geteilt (Kilopreis).
  * Brutto = Netto x 1,07 bzw. 1,19 (+ 0,15 EUR Pfand).
  * Einheit: KG, wenn das Gebinde in KG ist oder nach Gewicht umgerechnet wurde, sonst STÜCK.
  * Pfand: wenn direkt nach dem Artikel eine Pfandzeile für eine "volle" Kiste
    (Flaschen/Gläser, z. B. Milch-Kiste, Joghurt-Kiste, VdF, MPK) folgt.
    Gemüsekisten (EuroPool, IFCO, Napfkiste ...) zählen nicht. Preisschild
    bekommt dann einen Stern.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Dict, List, Optional

import pdfplumber
from reportlab.lib.colors import Color, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

# ---------------------------------------------------------------- Konfiguration
PFAND_AUFSCHLAG = Decimal("0.15")
MWST = {"7": Decimal("1.07"), "19": Decimal("1.19")}
# Pfandzeilen, deren Text eines dieser Muster enthält, bedeuten Pfand für den Kunden.
KUNDEN_PFAND = re.compile(r"\bvoll\b", re.IGNORECASE)

# Spaltengrenzen (linke Kante in PDF-Punkten) des Terra-Rechnungslayouts.
# Jedes Zeichen wird anhand seiner x-Mitte einer Spalte zugeordnet.
SPALTEN = [
    ("artnr", 80),
    ("hrk", 121.5),
    ("ik", 140.5),
    ("artikel", 157),
    ("herst", 334.5),
    ("gebinde", 356),
    ("preis", 392),
    ("best", 424),
    ("lief", 451),
    ("gmenge", 480),
    ("gpreis", 514),
    ("mwst", 547.5),
    ("flag", 560),
]


# ---------------------------------------------------------------- Datenmodell
@dataclass
class Zeile:
    seite: int
    top: float
    felder: Dict[str, str]

    def __getitem__(self, k: str) -> str:
        return self.felder.get(k, "")


@dataclass
class Artikel:
    artnr: str
    name: str
    gebinde: str
    einzelpreis: Decimal
    lief: Decimal
    gmenge: str
    gpreis: Optional[Decimal]
    mwst: str
    pfand: bool = False
    pfand_text: str = ""
    nicht_lieferbar: bool = False
    hinweise: List[str] = field(default_factory=list)

    # berechnet
    netto: Decimal = Decimal(0)
    brutto: Decimal = Decimal(0)
    einheit: str = ""


def zahl(s: str) -> Optional[Decimal]:
    s = s.strip().replace(".", "").replace(",", ".")
    m = re.match(r"^-?\d+(\.\d+)?", s)
    return Decimal(m.group(0)) if m else None


# ---------------------------------------------------------------- PDF lesen
def lese_zeilen(pdf_pfad: Path) -> (List[Zeile], Dict[str, str]):
    zeilen: List[Zeile] = []
    meta: Dict[str, str] = {}
    with pdfplumber.open(str(pdf_pfad)) as pdf:
        for nr, seite in enumerate(pdf.pages, 1):
            text = seite.extract_text() or ""
            if not meta:
                m = re.search(r"Rechnung:\s*(\S+)", text)
                if m:
                    meta["rechnung"] = m.group(1)
                m = re.search(r"Belegdatum\s+(\d{2}\.\d{2}\.\d{2,4})", text)
                if m:
                    meta["datum"] = m.group(1)

            chars = sorted(seite.chars, key=lambda c: (c["top"], c["x0"]))
            # Zeichen zu Zeilen gruppieren (MwSt-Spalte sitzt ~1-2pt tiefer)
            gruppen: List[List[dict]] = []
            for c in chars:
                if gruppen and abs(c["top"] - gruppen[-1][0]["top"]) <= 3.5:
                    gruppen[-1].append(c)
                else:
                    gruppen.append([c])
            for g in gruppen:
                felder: Dict[str, List[dict]] = {}
                for c in g:
                    xm = (c["x0"] + c["x1"]) / 2
                    name = None
                    for spname, links in SPALTEN:
                        if xm >= links:
                            name = spname
                    if name:
                        felder.setdefault(name, []).append(c)
                zeilen.append(Zeile(nr, g[0]["top"], {k: _text(v) for k, v in felder.items()}))
    return zeilen, meta


def _text(chars: List[dict]) -> str:
    chars = sorted(chars, key=lambda c: c["x0"])
    out = ""
    prev = None
    for c in chars:
        if prev is not None and c["x0"] - prev["x1"] > 1.2 and not out.endswith(" "):
            out += " "
        out += c["text"]
        prev = c
    return re.sub(r"\s+", " ", out).strip()


ARTNR = re.compile(r"^(\d{5,9}|X-\d+)$")


def parse_rechnung(pdf_pfad: Path):
    zeilen, meta = lese_zeilen(pdf_pfad)
    artikel: List[Artikel] = []
    uebersprungen: List[str] = []
    letzter: Optional[Artikel] = None  # letzte Zeile mit Art.-Nr., falls Produkt

    tabelle_ab: Dict[int, float] = {}  # pro Seite: y-Position der Spaltenüberschrift
    for z in zeilen:
        if z["artnr"].startswith("Art.-Nr") and z.seite not in tabelle_ab:
            tabelle_ab[z.seite] = z.top
    for z in zeilen:
        if z.seite not in tabelle_ab or z.top <= tabelle_ab[z.seite]:
            continue  # Briefkopf / Seitenkopf
        artnr = z["artnr"].replace(" ", "")
        if not ARTNR.match(artnr):
            if "nicht lieferbar" in z["artikel"].lower() and letzter is not None:
                letzter.nicht_lieferbar = True
            continue

        name = z["artikel"]
        mwst = z["mwst"].replace(" ", "")
        if mwst not in MWST:
            # Pfand (P7/P19), Gutschriften, Kalender etc.
            if "PFAND" in name.upper() and letzter is not None:
                lief = zahl(z["lief"]) or Decimal(0)
                if lief > 0 and KUNDEN_PFAND.search(name):
                    letzter.pfand = True
                    letzter.pfand_text = name.lstrip("-").strip()
            elif "PFAND" not in name.upper():
                uebersprungen.append(f"{artnr} {name} (MwSt-Code '{mwst or '-'}')")
            letzter = None
            continue

        a = Artikel(
            artnr=artnr,
            name=name,
            gebinde=z["gebinde"],
            einzelpreis=zahl(z["preis"]) or Decimal(0),
            lief=zahl(z["lief"]) or Decimal(0),
            gmenge=z["gmenge"],
            gpreis=zahl(z["gpreis"]),
            mwst=mwst,
        )
        artikel.append(a)
        letzter = a

    return artikel, uebersprungen, meta


# ---------------------------------------------------------------- Preise
STUECK_IM_NAMEN = re.compile(r"(\d+)\s*(?:-\s*(\d+))?\s*St\b")
KG_IM_NAMEN = re.compile(r"(\d+(?:,\d+)?)\s*kg\b", re.I)


def berechne(a: Artikel) -> None:
    einheit_geb = re.sub(r"[\d,.\s]", "", a.gebinde).upper()
    netto = a.einzelpreis
    pro_kg = einheit_geb == "KG"

    # Großgebinde mit Gewicht im Namen (z. B. "Olivenmix in Öl 4,55kg", 1 GL) -> Kilopreis.
    # Nur über 1 kg: Packungen wie "Weizenmehl 1kg" bleiben Stückware.
    m_kg = KG_IM_NAMEN.search(a.name)
    kg = Decimal(m_kg.group(1).replace(",", ".")) if m_kg else None
    m_st = STUECK_IM_NAMEN.search(a.name)

    if einheit_geb == "KI" and m_st:
        netto = netto / Decimal(m_st.group(1))
    elif not pro_kg and kg and kg > 1:
        netto = netto / kg
        pro_kg = True
    elif einheit_geb == "KI":
        a.hinweise.append("Kiste ohne Stückzahl im Namen – Preis gilt pro Kiste")
    if einheit_geb not in ("KG", "KI", "ST", "GL", "FL", "BE", "EI", "KT", "SC", "BTL", "DO", "LT", "BD", "PK", "TB", "DS", "BT"):
        a.hinweise.append(f"unbekannte Gebinde-Einheit '{a.gebinde}'")

    # Plausibilität: Gesamtmenge x Einzelpreis == Gesamtpreis
    gm = zahl(a.gmenge)
    if gm is not None and a.gpreis is not None:
        if abs(gm * a.einzelpreis - a.gpreis) > Decimal("0.02"):
            a.hinweise.append(
                f"Prüfen: {a.gmenge} x {a.einzelpreis} != {a.gpreis} (Spalten evtl. falsch gelesen)"
            )

    brutto = netto * MWST[a.mwst] + (PFAND_AUFSCHLAG if a.pfand else 0)
    a.netto = netto
    a.brutto = brutto.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    a.einheit = "KG" if pro_kg else "STÜCK"


def euro(d: Decimal) -> str:
    return f"{d:.2f}".replace(".", ",")


# ---------------------------------------------------------------- PDF erzeugen
def zeichne_schilder(artikel: List[Artikel], ziel: Path, spalten: int, reihen: int,
                     klemmrand: float, metas: List[Dict[str, str]]) -> None:
    meta = metas[0]
    breite, hoehe = A4
    rand = 8 * mm
    zb = (breite - 2 * rand) / spalten
    zh = (hoehe - 2 * rand) / reihen
    pro_seite = spalten * reihen
    grau = Color(0.55, 0.55, 0.55)
    schnitt = Color(0.75, 0.75, 0.75)

    c = canvas.Canvas(str(ziel), pagesize=A4)
    c.setTitle(f"Preisschilder {meta.get('rechnung', '')}")

    for i, a in enumerate(artikel):
        if i and i % pro_seite == 0:
            c.showPage()
        pos = i % pro_seite
        x = rand + (pos % spalten) * zb
        y = hoehe - rand - (pos // spalten + 1) * zh

        # Schnittrahmen
        c.setStrokeColor(schnitt)
        c.setLineWidth(0.5)
        c.setDash(3, 2)
        c.rect(x, y, zb, zh)
        c.setDash()

        pad = 4 * mm
        innen = zb - 2 * pad
        klemm = klemmrand * mm  # unterer Streifen zum Anklemmen am Regal, darf verdeckt werden

        # Trennlinie über dem Klemmstreifen
        c.setStrokeColor(schnitt)
        c.setLineWidth(0.3)
        c.setDash(1, 2)
        c.line(x + 2 * mm, y + klemm, x + zb - 2 * mm, y + klemm)
        c.setDash()

        # Preisgröße vorab bestimmen, damit der Name den Rest der Höhe bekommt
        preis = f"{euro(a.brutto)} €"
        einheit = f" / {a.einheit}"
        stern = " *" if a.pfand else ""
        pg, eg = 26, 13
        while (stringWidth(preis, "Helvetica-Bold", pg) + stringWidth(einheit + stern, "Helvetica", eg)) > innen and pg > 14:
            pg -= 1
        py = y + klemm + 3 * mm

        # Name: so groß wie möglich, ohne in den Preis zu laufen
        platz = (y + zh - pad) - (py + pg * 0.75 + 2 * mm)
        for groesse in (15, 14, 13, 12, 11, 10, 9, 8, 7):
            zeilen = umbrechen(a.name, "Helvetica-Bold", groesse, innen)
            if groesse * (1 + 1.15 * (len(zeilen) - 1)) + groesse * 0.25 <= platz:
                break
        c.setFillColor(black)
        c.setFont("Helvetica-Bold", groesse)
        ty = y + zh - pad - groesse
        for zeile in zeilen:
            c.drawString(x + pad, ty, zeile)
            ty -= groesse * 1.15

        # Preis
        c.setFont("Helvetica-Bold", pg)
        c.drawString(x + pad, py, preis)
        px = x + pad + stringWidth(preis, "Helvetica-Bold", pg)
        c.setFont("Helvetica", eg)
        c.drawString(px, py, einheit)
        if stern:
            px += stringWidth(einheit, "Helvetica", eg)
            c.setFont("Helvetica-Bold", eg + 4)
            c.drawString(px, py, stern)

        # Fußzeile im Klemmstreifen (darf vom Regal verdeckt werden)
        c.setFillColor(grau)
        c.setFont("Helvetica", 6.5)
        info = f"Art. {a.artnr}"
        if meta.get("datum"):
            info += f"  ·  {meta['datum']}"
        if a.pfand:
            info += f"  ·  * inkl. {euro(PFAND_AUFSCHLAG)} € Pfand"
        c.drawString(x + pad, y + klemm / 2 - 2.3, info)

    c.showPage()
    zeichne_uebersicht(c, artikel, metas)
    c.save()


def zeichne_uebersicht(c: canvas.Canvas, artikel: List[Artikel], metas: List[Dict[str, str]]) -> None:
    """Tabelle aller Artikel mit Preisen zum Abheften (falls ein Schild verloren geht)."""
    breite, hoehe = A4
    rand = 13 * mm
    # (Titel, Breite, Ausrichtung)
    spalten = [("Art.-Nr.", 55, "l"), ("Artikel", 205, "l"), ("Gebinde", 50, "l"),
               ("EK netto", 50, "r"), ("MwSt", 35, "r"), ("Pfand", 30, "c"), ("Verkaufspreis", 85, "r")]
    zeile_h = 11.6
    schrift = 8.5
    grau = Color(0.45, 0.45, 0.45)
    streifen = Color(0.94, 0.94, 0.94)

    rechnungen = ", ".join(
        f"{m.get('rechnung', '?')} vom {m.get('datum', '?')}" for m in metas)
    zeilen = sorted(artikel, key=lambda a: a.name.lower())

    def kopf(fortsetzung: bool) -> float:
        y = hoehe - rand
        c.setFillColor(black)
        c.setFont("Helvetica-Bold", 15)
        c.drawString(rand, y - 15, "Preisübersicht" + (" (Fortsetzung)" if fortsetzung else ""))
        c.setFont("Helvetica", 9)
        c.setFillColor(grau)
        c.drawString(rand, y - 29, f"Rechnung {rechnungen}  ·  {len(artikel)} Artikel  ·  alphabetisch")
        y -= 48
        c.setFillColor(black)
        c.setFont("Helvetica-Bold", schrift)
        x = rand
        for titel, w, ausr in spalten:
            text_zelle(titel, x, y, w, ausr)
            x += w
        c.setStrokeColor(black)
        c.setLineWidth(0.8)
        c.line(rand, y - 4, rand + sum(w for _, w, _ in spalten), y - 4)
        return y - zeile_h - 2

    def text_zelle(text: str, x: float, y: float, w: float, ausr: str) -> None:
        font = c._fontname
        pad = 3
        while text and stringWidth(text, font, schrift) > w - 2 * pad:
            text = text[:-2] + "…"
        if ausr == "r":
            c.drawRightString(x + w - pad, y, text)
        elif ausr == "c":
            c.drawCentredString(x + w / 2, y, text)
        else:
            c.drawString(x + pad, y, text)

    y = kopf(False)
    for i, a in enumerate(zeilen):
        if y < rand + 14:
            c.showPage()
            y = kopf(True)
        if i % 2 == 0:
            c.setFillColor(streifen)
            c.rect(rand, y - 3.5, sum(w for _, w, _ in spalten), zeile_h, stroke=0, fill=1)
        werte = [a.artnr, a.name, a.gebinde, f"{euro(a.einzelpreis)} €", f"{a.mwst} %",
                 "*" if a.pfand else "", f"{euro(a.brutto)} € / {a.einheit}"]
        x = rand
        for (titel, w, ausr), wert in zip(spalten, werte):
            c.setFillColor(black)
            c.setFont("Helvetica-Bold" if titel == "Verkaufspreis" else "Helvetica", schrift)
            text_zelle(wert, x, y, w, ausr)
            x += w
        y -= zeile_h

    c.setFillColor(grau)
    c.setFont("Helvetica", 8)
    c.drawString(rand, max(y - 8, rand), f"* Verkaufspreis enthält {euro(PFAND_AUFSCHLAG)} € Pfand.  "
                 "EK netto = Einzelpreis laut Rechnung (pro KG, Stück bzw. Kiste).")
    c.showPage()


def umbrechen(text: str, font: str, groesse: float, max_breite: float) -> List[str]:
    woerter = text.split()
    zeilen: List[str] = []
    akt = ""
    for w in woerter:
        probe = (akt + " " + w).strip()
        if stringWidth(probe, font, groesse) <= max_breite or not akt:
            akt = probe
        else:
            zeilen.append(akt)
            akt = w
    if akt:
        zeilen.append(akt)
    return zeilen


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Preisschilder aus Terra-Rechnung(en) erzeugen")
    ap.add_argument("rechnungen", nargs="+", type=Path, help="Rechnungs-PDF(s)")
    ap.add_argument("-o", "--ausgabe", type=Path, help="Ziel-PDF (Standard: Preisschilder_<Rechnung>.pdf neben der Rechnung)")
    ap.add_argument("--spalten", type=int, default=3)
    ap.add_argument("--reihen", type=int, default=7)
    ap.add_argument("--klemmrand", type=float, default=10,
                    help="Höhe des unteren Streifens zum Anklemmen in mm (Standard: 10)")
    args = ap.parse_args(argv)

    alle: List[Artikel] = []
    metas: List[Dict[str, str]] = []
    for pfad in args.rechnungen:
        artikel, uebersprungen, meta = parse_rechnung(pfad)
        metas.append(meta)
        print(f"\n=== {pfad.name}  (Rechnung {meta.get('rechnung', '?')}, {meta.get('datum', '?')})")
        for a in artikel:
            if a.nicht_lieferbar or a.lief <= 0 or not a.gpreis:
                print(f"  übersprungen (nicht geliefert): {a.artnr} {a.name}")
                continue
            if a.einzelpreis <= 0:
                print(f"  übersprungen (Preis 0): {a.artnr} {a.name}")
                continue
            berechne(a)
            alle.append(a)
        for u in uebersprungen:
            print(f"  übersprungen: {u}")

    # Doppelte Artikel (gleiche Art.-Nr.) nur einmal drucken
    gesehen = {}
    for a in alle:
        gesehen.setdefault(a.artnr, a)
    alle = list(gesehen.values())

    print(f"\n{'Art.-Nr.':<9} {'Artikel':<52} {'Gebinde':>7} {'EK':>7} {'MwSt':>4} {'Pf':>2} {'Brutto':>8}")
    for a in alle:
        print(f"{a.artnr:<9} {a.name[:52]:<52} {a.gebinde:>7} {euro(a.einzelpreis):>7} {a.mwst:>4} "
              f"{'*' if a.pfand else '':>2} {euro(a.brutto):>6} €/{a.einheit}")
        for h in a.hinweise:
            print(f"          ⚠️  {h}")
    hinweise = sum(1 for a in alle if a.hinweise)

    if args.ausgabe:
        ziel = args.ausgabe
    else:
        nr = (metas[0].get("rechnung") or args.rechnungen[0].stem).replace("/", "-")
        ziel = args.rechnungen[0].with_name(f"Preisschilder_{nr}.pdf")
    try:
        zeichne_schilder(alle, ziel, args.spalten, args.reihen, args.klemmrand, metas)
    except OSError:
        # Neben der Rechnung darf nicht geschrieben werden (z. B. Mail-Anhang direkt aus Apple Mail
        # gezogen) -> auf den Schreibtisch, notfalls nach Downloads oder in den Benutzerordner
        if args.ausgabe:
            raise
        for ordner in (Path.home() / "Desktop", Path.home() / "Downloads", Path.home()):
            ziel = ordner / ziel.name
            try:
                zeichne_schilder(alle, ziel, args.spalten, args.reihen, args.klemmrand, metas)
                break
            except OSError:
                if ordner == Path.home():
                    raise
    print(f"\n{len(alle)} Preisschilder -> {ziel}")
    if hinweise:
        print(f"⚠️  {hinweise} Artikel mit Hinweisen – bitte oben prüfen.")
    # Fertiges PDF gleich öffnen (klappt es nicht, z. B. ohne Bildschirm, ist das egal)
    try:
        if sys.platform == "win32":
            os.startfile(str(ziel))
        elif sys.platform == "darwin":
            subprocess.run(["open", str(ziel)])
        else:
            subprocess.run(["xdg-open", str(ziel)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
