#!/usr/bin/env python3
"""Transkribiert ein YouTube-Video zu Text.

Drei Wege werden probiert (in dieser Reihenfolge):
  1. Untertitel via `youtube-transcript-api` (schnell).
  2. Untertitel via `yt-dlp` (android-Player-Client, umgeht IP-Sperren).
  3. Fallback: Audio mit `yt-dlp` laden und lokal mit Whisper transkribieren.

Beispiel:
    python transcribe.py "https://www.youtube.com/watch?v=dQw4w9WgXcQ" \
        --languages de en --format text --output transcript.txt
"""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path


def extract_video_id(url_or_id: str) -> str:
    """Extrahiert die 11-stellige Video-ID aus URL, Kurzlink oder roher ID."""
    url_or_id = url_or_id.strip()
    # Bereits eine reine Video-ID?
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url_or_id):
        return url_or_id
    patterns = [
        r"(?:v=|/shorts/|/embed/|/v/|youtu\.be/|/live/)([A-Za-z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url_or_id)
        if match:
            return match.group(1)
    raise ValueError(f"Konnte keine YouTube-Video-ID aus '{url_or_id}' ermitteln.")


def _seconds_to_srt_time(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, millis = divmod(millis, 3600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _fetch_captions(video_id: str, languages, proxy=None):
    """Holt Untertitel als Liste von Segmenten [{text, start, duration}].

    Unterstützt sowohl die ältere (0.6.x, statisch) als auch die neuere
    (1.x, instanzbasiert) API von youtube-transcript-api. Ein optionaler
    HTTP(S)-Proxy hilft, YouTube-IP-Sperren (z. B. auf Cloud-IPs) zu umgehen.
    """
    from youtube_transcript_api import YouTubeTranscriptApi

    # Ältere API (0.6.x): statische Methode get_transcript.
    if hasattr(YouTubeTranscriptApi, "get_transcript"):
        kwargs = {"languages": list(languages)}
        if proxy:
            kwargs["proxies"] = {"http": proxy, "https": proxy}
        raw = YouTubeTranscriptApi.get_transcript(video_id, **kwargs)
        return [{"text": s["text"], "start": s["start"], "duration": s["duration"]} for s in raw]

    # Neuere API (>=1.0): instanzbasiert mit .fetch().
    api_kwargs = {}
    if proxy:
        from youtube_transcript_api.proxies import GenericProxyConfig

        api_kwargs["proxy_config"] = GenericProxyConfig(http_url=proxy, https_url=proxy)
    fetched = YouTubeTranscriptApi(**api_kwargs).fetch(video_id, languages=list(languages))
    return [{"text": s.text, "start": s.start, "duration": s.duration} for s in fetched]


def _parse_json3(path: Path):
    """Wandelt eine YouTube-json3-Untertiteldatei in Segmente um."""
    data = json.loads(path.read_text(encoding="utf-8"))
    segments = []
    for event in data.get("events", []):
        segs = event.get("segs") or []
        text = "".join(s.get("utf8", "") for s in segs).strip()
        if not text:
            continue
        start = event.get("tStartMs", 0) / 1000.0
        duration = event.get("dDurationMs", 0) / 1000.0
        segments.append({"text": text, "start": start, "duration": duration})
    return segments


def _fetch_captions_ytdlp(
    video_id, languages, workdir: Path, player_client, proxy=None, cookies=None
):
    """Lädt Untertitel via yt-dlp (json3) und gibt Segmente zurück.

    Dieser Weg nutzt einen alternativen Player-Client (Standard: android) und
    umgeht damit meist die YouTube-IP-Sperre, die `youtube-transcript-api`
    trifft — funktioniert also oft auch auf Cloud-/Rechenzentrum-IPs.
    """
    import yt_dlp

    url = f"https://www.youtube.com/watch?v={video_id}"
    last_error = None
    # Sprachen einzeln probieren: schlägt eine fehl (z. B. nicht vorhanden oder
    # HTTP 429), soll das die anderen nicht abbrechen.
    for lang in languages:
        ydl_opts = {
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": [lang],
            "subtitlesformat": "json3",
            "outtmpl": str(workdir / "%(id)s.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "extractor_args": {"youtube": {"player_client": [player_client]}},
        }
        if proxy:
            ydl_opts["proxy"] = proxy
        if cookies:
            ydl_opts["cookiefile"] = cookies
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
        matches = sorted(workdir.glob(f"{video_id}.{lang}*.json3"))
        if matches:
            return _parse_json3(matches[0])

    if last_error is not None:
        raise last_error
    return []


def _download_audio(video_id: str, workdir: Path, player_client, proxy=None, cookies=None) -> Path:
    """Lädt die beste Audiospur via yt-dlp und gibt den Dateipfad zurück.

    proxy/cookies helfen, YouTube-Bot-Prüfungen und IP-Sperren zu umgehen.
    """
    import yt_dlp

    outtmpl = str(workdir / "%(id)s.%(ext)s")
    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }
        ],
        "extractor_args": {"youtube": {"player_client": [player_client]}},
    }
    if proxy:
        ydl_opts["proxy"] = proxy
    if cookies:
        ydl_opts["cookiefile"] = cookies
    url = f"https://www.youtube.com/watch?v={video_id}"
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    audio_files = list(workdir.glob(f"{video_id}.*"))
    if not audio_files:
        raise RuntimeError("Audio-Download fehlgeschlagen: keine Datei erzeugt.")
    return audio_files[0]


def _transcribe_with_whisper(audio_path: Path, model_name: str, languages):
    """Transkribiert eine Audiodatei mit Whisper zu Segmenten."""
    import whisper

    model = whisper.load_model(model_name)
    language = languages[0] if languages else None
    result = model.transcribe(str(audio_path), language=language, verbose=False)
    return [
        {
            "text": seg["text"].strip(),
            "start": seg["start"],
            "duration": seg["end"] - seg["start"],
        }
        for seg in result.get("segments", [])
    ]


def format_output(segments, fmt: str) -> str:
    if fmt == "json":
        return json.dumps(segments, ensure_ascii=False, indent=2)
    if fmt == "srt":
        lines = []
        for i, seg in enumerate(segments, start=1):
            start = _seconds_to_srt_time(seg["start"])
            end = _seconds_to_srt_time(seg["start"] + seg["duration"])
            lines.append(f"{i}\n{start} --> {end}\n{seg['text']}\n")
        return "\n".join(lines)
    # text
    return " ".join(seg["text"].strip() for seg in segments).strip()


def transcribe(
    video_id,
    languages,
    force_whisper,
    whisper_model,
    player_client="android",
    proxy=None,
    cookies=None,
):
    """Gibt (segments, source) zurück.

    source ist einer von: 'captions' (youtube-transcript-api),
    'captions-ytdlp' (yt-dlp-Untertitel) oder 'whisper' (Audio-Fallback).
    """
    if not force_whisper:
        # 1. youtube-transcript-api (schnell, aber auf Cloud-IPs oft gesperrt).
        try:
            segments = _fetch_captions(video_id, languages, proxy=proxy)
            if segments:
                return segments, "captions"
        except Exception as exc:  # noqa: BLE001
            print(
                f"[info] youtube-transcript-api fehlgeschlagen ({exc}). "
                f"Versuche yt-dlp-Untertitel ...",
                file=sys.stderr,
            )

        # 2. yt-dlp-Untertitel via alternativem Player-Client (umgeht IP-Sperre).
        try:
            with tempfile.TemporaryDirectory() as tmp:
                segments = _fetch_captions_ytdlp(
                    video_id,
                    languages,
                    Path(tmp),
                    player_client,
                    proxy=proxy,
                    cookies=cookies,
                )
            if segments:
                return segments, "captions-ytdlp"
        except Exception as exc:  # noqa: BLE001
            print(
                f"[info] Keine yt-dlp-Untertitel ({exc}). " f"Wechsle zu Whisper-Fallback ...",
                file=sys.stderr,
            )

    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        print("[info] Lade Audio herunter ...", file=sys.stderr)
        audio_path = _download_audio(
            video_id, workdir, player_client, proxy=proxy, cookies=cookies
        )
        print(
            f"[info] Transkribiere mit Whisper (Modell: {whisper_model}) ...",
            file=sys.stderr,
        )
        segments = _transcribe_with_whisper(audio_path, whisper_model, languages)
    return segments, "whisper"


def main():
    parser = argparse.ArgumentParser(description="Transkribiert ein YouTube-Video zu Text.")
    parser.add_argument("url", help="YouTube-URL, Kurzlink oder Video-ID")
    parser.add_argument(
        "--languages",
        nargs="+",
        default=["de", "en"],
        help="Bevorzugte Sprachen (Standard: de en)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "srt", "json"],
        default="text",
        help="Ausgabeformat (Standard: text)",
    )
    parser.add_argument("--output", help="Ausgabedatei (Standard: stdout)")
    parser.add_argument(
        "--whisper-model",
        default="base",
        choices=["tiny", "base", "small", "medium", "large"],
        help="Whisper-Modell für den Fallback (Standard: base)",
    )
    parser.add_argument(
        "--force-whisper",
        action="store_true",
        help="Untertitel überspringen und immer Audio transkribieren",
    )
    parser.add_argument(
        "--proxy",
        default=None,
        help=(
            "HTTP(S)-Proxy-URL (z. B. http://user:pass@host:port). Nötig, wenn "
            "YouTube die IP sperrt (typisch in Cloud-/Rechenzentrum-Umgebungen)."
        ),
    )
    parser.add_argument(
        "--cookies",
        default=None,
        help=(
            "Pfad zu einer cookies.txt (Netscape-Format) für yt-dlp, um "
            "Bot-Prüfungen/Alterssperren zu umgehen."
        ),
    )
    parser.add_argument(
        "--player-client",
        default="android",
        help=(
            "yt-dlp-Player-Client für Untertitel/Audio (Standard: android). "
            "Der android-Client umgeht meist YouTube-IP-Sperren auf Cloud-IPs. "
            "Bei DRM-/Format-Fehlern alternativ 'web', 'ios' oder 'tv' probieren."
        ),
    )
    args = parser.parse_args()

    try:
        video_id = extract_video_id(args.url)
    except ValueError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2

    try:
        segments, source = transcribe(
            video_id,
            args.languages,
            args.force_whisper,
            args.whisper_model,
            player_client=args.player_client,
            proxy=args.proxy,
            cookies=args.cookies,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Fehler bei der Transkription: {exc}", file=sys.stderr)
        return 1

    if not segments:
        print("Fehler: Kein Transkript erzeugt.", file=sys.stderr)
        return 1

    print(f"[info] Quelle: {source} | Segmente: {len(segments)}", file=sys.stderr)
    output = format_output(segments, args.format)

    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
        print(f"[info] Gespeichert nach: {args.output}", file=sys.stderr)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
