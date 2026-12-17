-- Preisschilder-Droplet: Rechnungs-PDF(s) auf das Programm ziehen.
-- Wird als "geöffnet bleibendes" Programm gebaut (osacompile -s): Die Arbeit läuft im Hintergrund,
-- der idle-Handler schaut regelmäßig nach. Dazwischen reagiert die App normal, Beenden geht jederzeit.
-- global statt property: property-Werte würde AppleScript beim Beenden in die App zurückschreiben
global job, tmp

on laufend()
	try
		return job is not ""
	on error
		set job to ""
		set tmp to ""
		return false
	end try
end laufend

on run
	try
		set dateien to choose file with prompt "Terra-Rechnung (PDF) auswählen:" of type {"com.adobe.pdf"} with multiple selections allowed
	on error number -128
		quit
		return
	end try
	starten(dateien)
end run

on open dateien
	starten(dateien)
end open

on starten(dateien)
	if laufend() then
		display dialog "Es werden gerade noch Preisschilder erstellt – bitte kurz warten." buttons {"OK"} default button 1
		return
	end if
	-- Alles Nötige liegt in der App selbst (Contents/Resources); die App darf also überall liegen.
	set skript to POSIX path of (path to me) & "Contents/Resources/preisschilder.sh"
	set args to ""
	repeat with d in dateien
		set args to args & " " & quoted form of POSIX path of d
	end repeat
	set tmp to do shell script "mktemp -d -t preisschilder"
	set job to do shell script "cd /tmp; (" & quoted form of skript & args & "; echo $? > " & quoted form of (tmp & "/rc") & ") > " & quoted form of (tmp & "/ausgabe.txt") & " 2>&1 < /dev/null & echo $!"
	-- Nur der erste Start dauert länger (Download von uv, Python, Bibliotheken): dann Bescheid geben
	if (do shell script "ls -d \"${XDG_CACHE_HOME:-$HOME/.cache}\"/preisschilder/uv-* >/dev/null 2>&1 && echo bekannt || true") is not "bekannt" then
		display notification "Erster Start: Das Programm lädt einmalig ca. 50 MB. Das kann ein bis zwei Minuten dauern." with title "Preisschilder werden erstellt …"
	end if
end starten

on idle
	if not laufend() then
		quit
		return 1
	end if
	if (do shell script "[ -f " & quoted form of (tmp & "/rc") & " ] && echo fertig || true") is not "fertig" then return 0.3
	set job to ""
	auswerten()
	quit
	return 1
end idle

on auswerten()
	set code to do shell script "cat " & quoted form of (tmp & "/rc")
	set ausgabe to do shell script "cat " & quoted form of (tmp & "/ausgabe.txt")
	set schluss to do shell script "tail -n 25 " & quoted form of (tmp & "/ausgabe.txt")
	do shell script "rm -rf " & quoted form of tmp
	if code is not "0" then
		display dialog "Fehler beim Erzeugen der Preisschilder:" & return & return & schluss buttons {"OK"} default button 1 with icon stop
		return
	end if
	set warnzeichen to character id 9888
	set warnungen to ""
	set vorher to ""
	repeat with z in paragraphs of ausgabe
		if z contains warnzeichen then set warnungen to warnungen & vorher & return & z & return & return
		if z does not contain warnzeichen then set vorher to (z as text)
	end repeat
	if warnungen is not "" then
		display dialog "Preisschilder erstellt – bitte diese Artikel prüfen:" & return & return & warnungen buttons {"OK"} default button 1 with icon caution
	end if
end auswerten

on quit
	if laufend() then
		-- Hintergrund-Job samt allen Unterprozessen (uv, Python, Download) beenden
		try
			do shell script "k() { for c in $(pgrep -P $1); do k $c; done; kill -TERM $1 2>/dev/null; }; k " & job & "; rm -rf " & quoted form of tmp & "; true"
		end try
		set job to ""
	end if
	continue quit
end quit
