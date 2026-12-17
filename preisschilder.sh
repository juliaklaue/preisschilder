#!/bin/bash
# Preisschilder aus Terra-Rechnung(en) erzeugen.
# Beim ersten Start wird das Hilfsprogramm uv (feste Version, Prüfsumme geprüft) in den Cache-Ordner
# ~/.cache/preisschilder geladen; uv besorgt dann Python und die Bibliotheken. Nichts wird systemweit installiert.
set -e
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
DIR="$(cd "$(dirname "$0")" && pwd)"

# ---- Automatisches Update von GitHub (still; ohne Internet geht es einfach mit der alten Version weiter)
REPO=juliaklaue/preisschilder
aktualisieren() {
  [ -z "$PREISSCHILDER_KEIN_UPDATE" ] && [ -f "$DIR/VERSION" ] || return 1
  NEU="$(curl -fsS --connect-timeout 3 --max-time 5 "https://raw.githubusercontent.com/$REPO/main/VERSION" 2>/dev/null | tr -d '[:space:]')" || return 1
  ALT="$(tr -d '[:space:]' < "$DIR/VERSION")"
  [ -n "$NEU" ] && [ "$NEU" != "$ALT" ] || return 1
  echo "Update von Version $ALT auf $NEU ..." >&2
  case "$DIR" in
    */Contents/Resources)   # Mac-App: neu bauen, an derselben Stelle
      curl -fsSL --max-time 120 "https://raw.githubusercontent.com/$REPO/main/mac-einrichten.sh" \
        | bash -s -- --ziel "${DIR%/Contents/Resources}" --still >&2 || return 1 ;;
    *)                      # Linux/Ordner: Dateien ersetzen (per mv, damit dieses laufende Skript heil bleibt)
      T="$(mktemp -d)"
      curl -fsSL --max-time 120 "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$T" || { rm -rf "$T"; return 1; }
      for f in preisschilder.py preisschilder.sh README.md VERSION; do
        [ -f "$T/preisschilder-main/$f" ] && cp -p "$T/preisschilder-main/$f" "$DIR/.$f.neu" && mv -f "$DIR/.$f.neu" "$DIR/$f"
      done
      rm -rf "$T" ;;
  esac
}
if aktualisieren; then
  export PREISSCHILDER_KEIN_UPDATE=1
  exec "$DIR/preisschilder.sh" "$@"
fi

UV_VERSION=0.13.12
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)   ZIEL=aarch64-apple-darwin;      SHA=d905e1a64548255c3ed1235fc933e5f7d0d5b7351d2b458c715d47577fe1412c ;;
  Darwin-x86_64)  ZIEL=x86_64-apple-darwin;       SHA=ed4e96c5b2c69dc1d3f0866ad5e3b659eeb6bd3e0f2dcf60b7c7d8fa39e77e72 ;;
  Linux-x86_64)   ZIEL=x86_64-unknown-linux-gnu;  SHA=0bc2e0afabc7791518b20545e54bc5dec8c401b4063ce4b5060133a73210f8ee ;;
  Linux-aarch64)  ZIEL=aarch64-unknown-linux-gnu; SHA=33566e9a9736a658745e843cae59e9d749c46b370ec1a96394a1bbae4cfc64bc ;;
  *) echo "Nicht unterstütztes System: $(uname -s) $(uname -m)" >&2; exit 1 ;;
esac

UVDIR="${XDG_CACHE_HOME:-$HOME/.cache}/preisschilder/uv-$UV_VERSION"
UV="$UVDIR/uv"
if [ ! -x "$UV" ]; then
  echo "Erster Start: lade uv $UV_VERSION herunter ..." >&2
  TMP="$(mktemp -d)"
  curl -fsSL -o "$TMP/uv.tar.gz" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$ZIEL.tar.gz"
  if command -v sha256sum >/dev/null; then IST="$(sha256sum "$TMP/uv.tar.gz")"; else IST="$(shasum -a 256 "$TMP/uv.tar.gz")"; fi
  if [ "${IST%% *}" != "$SHA" ]; then
    echo "Prüfsumme von uv stimmt nicht – Abbruch." >&2
    exit 1
  fi
  tar -xzf "$TMP/uv.tar.gz" -C "$TMP"
  mkdir -p "$UVDIR"
  mv "$TMP/uv-$ZIEL/uv" "$UV"
fi

# only-managed: uv nutzt sein eigenes Python. Das vermeidet u. a. Apples /usr/bin/python3-Platzhalter,
# der auf Macs ohne Entwicklerwerkzeuge nur einen Installationsdialog öffnet.
exec "$UV" run --quiet --isolated --no-project --python ">=3.10" --python-preference only-managed \
  --with pdfplumber --with reportlab "$DIR/preisschilder.py" "$@"
