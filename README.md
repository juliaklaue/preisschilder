# Preisschilder aus Terra-Rechnungen

Anleitung mit Bildern: https://claude.ai/artifact/UtNDkDgvgyACLD4BCde583

**Mac:** Einmalig im Terminal ausführen (⌘ + Leertaste, „Terminal“, Enter):

    curl -fsSL https://raw.githubusercontent.com/juliaklaue/preisschilder/main/mac-einrichten.sh | bash

Das legt **Preisschilder.app** in den Ordner Programme (ohne macOS-Warnung). Die App enthält alles
und darf verschoben werden. Danach die Rechnungs-PDF auf **Preisschilder.app** ziehen
(oder doppelklicken und PDF auswählen). Das Schilder-PDF öffnet sich automatisch; Artikel mit
Hinweisen werden in einem Dialog angezeigt.

**Windows:** [Zip herunterladen](https://github.com/juliaklaue/preisschilder/archive/refs/heads/main.zip),
entpacken (Rechtsklick → „Alle extrahieren…“) und die Rechnungs-PDF im Explorer auf **preisschilder.bat**
ziehen. Beim ersten Start lädt die BAT das Hilfsprogramm uv (feste Version, Prüfsumme wird kontrolliert)
in den Unterordner `windows\`. uv nutzt ein vorhandenes Python ab 3.9 oder lädt selbst eins herunter,
dazu die Bibliotheken. Keine Admin-Rechte, nichts wird systemweit installiert. *Noch ungetestet.*

**Linux:** [Zip herunterladen](https://github.com/juliaklaue/preisschilder/archive/refs/heads/main.zip),
entpacken, dann `./preisschilder.sh ~/Downloads/Rechnung.pdf`. Braucht nur `curl` und `tar`; uv und
Python werden beim ersten Start nach `~/.cache/preisschilder` bzw. in den uv-Cache geladen.

**Updates** kommen automatisch: Bei jedem Start schaut das Programm kurz nach, ob es auf GitHub eine
neue Version gibt (Datei `VERSION`), und installiert sie dann selbst. Ohne Internet läuft einfach die
vorhandene Version. Mit der Umgebungsvariable `PREISSCHILDER_KEIN_UPDATE=1` lässt sich das abschalten.
Beim allerersten Start wird einmalig ca. 50 MB geladen (uv, Python, Bibliotheken), danach geht es offline.

Erzeugt `Preisschilder_RG26-155156.pdf` neben der Rechnung (geht das nicht, z. B. bei einem Anhang direkt aus Apple Mail: auf dem Schreibtisch) (A4, 3×7 Schilder, Schnittlinien gestrichelt)
öffnet es gleich und listet im Terminal alle Artikel mit berechnetem Preis sowie alles Übersprungene auf.
Am Ende des PDFs steht eine **Preisübersicht** (alle Artikel alphabetisch mit Art.-Nr., Gebinde, EK netto,
MwSt, Pfand und Verkaufspreis) zum Abheften, falls ein Schild verloren geht. Am besten einseitig drucken,
damit die Übersicht nicht auf der Rückseite eines Schilderbogens landet.

Unten hat jedes Schild einen 10 mm hohen Streifen zum Anklemmen am Regal (gepunktete Linie). Darin steht nur die
Fußzeile (Art.-Nr., Datum, Pfandhinweis), die verdeckt werden darf.

Optionen: `-o ziel.pdf`, `--spalten 2 --reihen 6` (größere Schilder), `--klemmrand 12` (Klemmstreifen in mm).
Mehrere Rechnungen auf einmal: einfach alle PDFs angeben → ein gemeinsames Schilder-PDF.

## Regeln
- Brutto = Einzelpreis × 1,07 bzw. 1,19 (MwSt-Spalte der Rechnung), gerundet auf Cent.
- Gebinde in KG → Preis pro KG, sonst pro STÜCK.
- Steht ein Gewicht über 1 kg im Namen („Olivenmix in Öl 4,55kg“, Gebinde 1 GL) → Preis ÷ Gewicht, pro KG.
- Gebinde „KI“ (Kiste) mit Stückzahl im Namen („12 St“, „18-20 St“) → Preis ÷ kleinste Stückzahl.
- Pfand: folgt direkt auf den Artikel eine Pfandzeile für eine *volle* Kiste (Milch-, Joghurt-Kiste,
  VdF, MPK …) → +0,15 € und Stern. Gemüsekisten (EuroPool, IFCO, Napfkiste) zählen nicht.
- Übersprungen: nicht gelieferte Artikel, Pfandzeilen, Pfand-Gutschriften, Gratisartikel (Kalender).
- Zeilen mit ⚠️ im Terminal bitte von Hand prüfen.

## Neue Version veröffentlichen
Änderungen committen, das Datum in `VERSION` hochsetzen (z. B. `2026-12-18`, bei mehreren am Tag
`2026-12-18.2`) und nach `main` pushen. Installierte Programme holen sich das beim nächsten Start.
