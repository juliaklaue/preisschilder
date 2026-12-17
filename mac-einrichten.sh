#!/bin/bash
# Preisschilder – Einrichtung für Mac.
# Lädt das Programm von GitHub, baut Preisschilder.app (alle Programmdateien stecken in der App)
# und legt sie in den Ordner Programme. Ist die App schon vorhanden, wird sie dort ersetzt, wo sie liegt.
#
# Aufruf im Terminal:
#   curl -fsSL https://raw.githubusercontent.com/juliaklaue/preisschilder/main/mac-einrichten.sh | bash
#
# Optionen (nutzt das automatische Update der App):  --ziel /Pfad/Preisschilder.app   --still
set -e
REPO=juliaklaue/preisschilder

# Alles steckt in einer Funktion, die erst am Ende aufgerufen wird:
# so läuft nichts, falls der Download per curl | bash unvollständig ankommt.
main() {
  ZIEL=""; STILL=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --ziel) ZIEL="$2"; shift 2 ;;
      --still) STILL=1; shift ;;
      *) shift ;;
    esac
  done

  BAU="$(mktemp -d)"
  trap 'rm -rf "$BAU"' EXIT
  [ -n "$STILL" ] || echo "Lade Preisschilder von GitHub ..."
  curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar -xz -C "$BAU"
  SRC="$BAU/preisschilder-main"

  APP="$BAU/Preisschilder.app"
  /usr/bin/osacompile -s -o "$APP" "$SRC/droplet.applescript"   # -s: App bleibt während der Arbeit ansprechbar
  cp "$SRC/preisschilder.py" "$SRC/preisschilder.sh" "$SRC/VERSION" "$APP/Contents/Resources/"
  chmod +x "$APP/Contents/Resources/preisschilder.sh"
  /usr/bin/codesign --force --sign - "$APP" 2>/dev/null   # Signatur nach dem Hinzufügen der Dateien erneuern

  # Wo soll die App hin? Vorhandene (eigene) App ersetzen, sonst Ordner Programme.
  if [ -z "$ZIEL" ]; then
    ZIEL="$(mdfind 'kMDItemFSName == "Preisschilder.app"' 2>/dev/null | grep -v '/\.Trash/' | while read -r p; do
      if [ -f "$p/Contents/Resources/preisschilder.py" ]; then echo "$p"; break; fi; done || true)"
  fi
  if [ -z "$ZIEL" ]; then
    if [ -w /Applications ]; then ZIEL=/Applications/Preisschilder.app; else mkdir -p "$HOME/Applications"; ZIEL="$HOME/Applications/Preisschilder.app"; fi
  fi
  if [ -f "$ZIEL/Contents/Resources/preisschilder.py" ]; then rm -rf "$ZIEL"; fi
  if [ -e "$ZIEL" ]; then ZIEL="${ZIEL%.app} neu.app"; rm -rf "$ZIEL"; fi
  mv "$APP" "$ZIEL"
  xattr -dr com.apple.quarantine "$ZIEL" 2>/dev/null || true   # sonst fragt macOS beim Start nach

  # Aufräumen: Ordner ~/Preisschilder aus älteren Versionen
  ALT="$HOME/Preisschilder"
  if [ -f "$ALT/preisschilder.sh" ]; then
    rm -f "$ALT"/{preisschilder.py,preisschilder.sh,requirements.txt,README.md,droplet.applescript,"Mac einrichten.command"}
    rm -rf "$ALT/Preisschilder.app" "$ALT/uv"
    rmdir "$ALT" 2>/dev/null || true
  fi

  [ -n "$STILL" ] && return 0
  echo
  echo "Fertig! Das Programm liegt hier: $ZIEL"
  echo "Rechnungs-PDF einfach auf Preisschilder.app ziehen. Updates kommen künftig automatisch."
  open -R "$ZIEL"
}

main "$@"
