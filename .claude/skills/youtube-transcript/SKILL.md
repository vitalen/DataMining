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

Erstellt ein Text-Transkript eines YouTube-Videos. Es werden drei Wege
probiert, in dieser Reihenfolge:

1. **Untertitel via `youtube-transcript-api`** (schnell, kein Download): Falls
   das Video Untertitel/Captions hat (manuell oder automatisch generiert).
2. **Untertitel via `yt-dlp`** (Fallback): Lädt die Untertitel über einen
   alternativen Player-Client (Standard: `android`). Das umgeht meist die
   YouTube-IP-Sperre, die Weg 1 auf Cloud-/Rechenzentrum-IPs trifft.
3. **Audio + Whisper** (letzter Fallback): Falls gar keine Untertitel verfügbar
   sind, wird die Audiospur mit `yt-dlp` heruntergeladen und lokal mit OpenAI
   **Whisper** transkribiert (benötigt `ffmpeg` + `openai-whisper`).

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
- `--player-client android` — yt-dlp-Player-Client (Standard: `android`). Bei
  DRM-/Format-Fehlern `web`, `ios` oder `tv` probieren.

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
Claude Code on the web). Dann scheitert Weg 1 (`youtube-transcript-api`) mit
`RequestBlocked/IpBlocked` und ein normaler `yt-dlp`-Download mit
`HTTP Error 403: Forbidden`. Das ist kein Fehler im Skript.

Deshalb versucht das Skript automatisch Weg 2 (`yt-dlp`-Untertitel über den
`android`-Player-Client) — dieser umgeht die IP-Sperre in der Praxis meistens,
auch ohne Proxy. Falls es dennoch nicht klappt:
- **Lokal ausführen**: Auf einem normalen Heim-/Büro-Anschluss läuft das Skill
  in der Regel ohne weitere Konfiguration.
- **Anderer Player-Client**: `--player-client web` / `ios` / `tv` probieren.
- **Proxy verwenden**: Residential-/rotierenden Proxy über `--proxy`
  durchreichen (Webshare, Bright Data o. ä.).
- **Cookies verwenden**: `--cookies cookies.txt` (aus dem Browser exportiert)
  gegen Bot-Prüfungen/Alterssperren.

## Hinweise

- Manche Videos sind altersbeschränkt, privat oder regional gesperrt — dann kann
  weder Untertitel-Abruf noch Audio-Download funktionieren. Die Fehlermeldung
  des Skripts gibt Auskunft.
- Das automatisch generierte Transkript von YouTube enthält keine
  Interpunktion/Groß-Kleinschreibung. Für saubere Prosa ist der Whisper-Weg
  (`--force-whisper`) meist besser.
- Netzwerkzugriff ist für beide Wege nötig.
