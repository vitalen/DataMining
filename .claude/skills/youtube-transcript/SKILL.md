---
name: youtube-transcript
description: >-
  Transkribiert ein YouTube-Video zu Text. Verwenden, wenn der Nutzer ein
  YouTube-Video (URL, Link oder Video-ID) transkribieren, verschriften, in Text
  umwandeln, dessen Untertitel/Captions holen oder zusammenfassen möchte.
  Transcribes a YouTube video to text — fetches existing captions or, as a
  fallback, downloads the audio and transcribes it with Whisper. Triggers:
  "YouTube transkribieren", "Transkript", "Untertitel", "transcribe youtube",
  "video to text", "captions".
---

# YouTube Transcript

Erstellt ein Text-Transkript eines YouTube-Videos. Es werden zwei Wege probiert,
in dieser Reihenfolge:

1. **Untertitel abrufen** (schnell, kein Download): Falls das Video bereits
   Untertitel/Captions hat (manuell erstellt oder automatisch generiert), werden
   diese über `youtube-transcript-api` geholt.
2. **Audio + Whisper** (Fallback): Falls keine Untertitel verfügbar sind, wird
   die Audiospur mit `yt-dlp` heruntergeladen und lokal mit OpenAI **Whisper**
   transkribiert.

## Verwendung

Das Skript `tools/transcribe.py` erledigt beide Wege automatisch:

```bash
python .claude/skills/youtube-transcript/tools/transcribe.py "<YOUTUBE_URL>"
```

Nützliche Optionen:

- `--languages de en` — bevorzugte Untertitelsprachen (Standard: `de en`).
- `--output transcript.txt` — Ausgabedatei (Standard: stdout).
- `--format {text,srt,json}` — Ausgabeformat mit/ohne Zeitstempel (Standard: `text`).
- `--whisper-model {tiny,base,small,medium,large}` — Whisper-Modellgröße für den
  Fallback (Standard: `base`; größer = genauer, aber langsamer).
- `--force-whisper` — Untertitel überspringen und immer Audio transkribieren
  (z. B. wenn die Auto-Captions schlecht sind).
- `--proxy http://user:pass@host:port` — HTTP(S)-Proxy. **Nötig in Cloud-/
  Rechenzentrum-Umgebungen**, in denen YouTube die IP sperrt (siehe unten).
- `--cookies cookies.txt` — Pfad zu exportierten Cookies (Netscape-Format) für
  `yt-dlp`, um Bot-Prüfungen/Alterssperren zu umgehen.

## Ablauf für den Assistenten

1. Prüfe, ob die benötigten Pakete installiert sind. Installiere fehlende:

   ```bash
   pip install -r .claude/skills/youtube-transcript/tools/requirements.txt
   ```

   Für den Whisper-Fallback wird zusätzlich **ffmpeg** benötigt (System-Paket):
   `ffmpeg -version` prüfen; falls nicht vorhanden, den Nutzer bitten es zu
   installieren (`apt-get install ffmpeg` / `brew install ffmpeg`).

2. Führe `transcribe.py` mit der URL des Nutzers aus. Reiche gewünschte
   Sprache/Format/Ausgabedatei als Optionen durch.

3. Falls nur der Whisper-Fallback greift, weise den Nutzer darauf hin, dass der
   Download + die Transkription je nach Videolänge und Modellgröße einige
   Minuten dauern kann. Für lange Videos ggf. `--whisper-model base` (schnell)
   vorschlagen.

## Wichtig: YouTube-IP-Sperren in Cloud-Umgebungen

YouTube blockiert Anfragen von Rechenzentrums-/Cloud-IPs (AWS, GCP, Azure, auch
Claude Code on the web). Dann schlagen **beide** Wege fehl:
`RequestBlocked/IpBlocked` beim Untertitel-Abruf bzw. `HTTP Error 403: Forbidden`
bei `yt-dlp`. Das ist kein Fehler im Skript.

Abhilfe:
- **Lokal ausführen**: Auf einem normalen Heim-/Büro-Anschluss funktioniert das
  Skill in der Regel ohne weitere Konfiguration.
- **Proxy verwenden**: In der Cloud einen Residential-/rotierenden Proxy über
  `--proxy` durchreichen (Webshare, Bright Data o. ä.).
- **Cookies verwenden**: `--cookies cookies.txt` (aus dem Browser exportiert)
  hilft beim `yt-dlp`-Weg gegen Bot-Prüfungen.

## Hinweise

- Manche Videos sind altersbeschränkt, privat oder regional gesperrt — dann kann
  weder Untertitel-Abruf noch Audio-Download funktionieren. Die Fehlermeldung
  des Skripts gibt Auskunft.
- Das automatisch generierte Transkript von YouTube enthält keine
  Interpunktion/Groß-Kleinschreibung. Für saubere Prosa ist der Whisper-Weg
  (`--force-whisper`) meist besser.
- Netzwerkzugriff ist für beide Wege nötig.
