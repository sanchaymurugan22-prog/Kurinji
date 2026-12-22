"""Speech to text, and text to speech, in English, Tamil and Hindi."""
import asyncio
import hashlib
import logging
import threading
import wave
from io import BytesIO

import numpy as np

from backend import db, media
from backend.config import DATA, WRITER

from . import writer

log = logging.getLogger("kurinji")
VOICES = {"en": "en-IN-NeerjaNeural", "ta": "ta-IN-PallaviNeural", "hi": "hi-IN-SwaraNeural"}
SPOKEN = DATA / "voice"
_lock = threading.Lock()
_whisper = {}


def hear(path, lang):
    """What was said in this recording. Gemini listens first, and Whisper on this computer is the spare."""
    x = media.read_sound(path, 16000)[:16000 * 60]
    if float(np.sqrt(np.mean(x ** 2))) < .0005:
        return "", "Nobody"
    with db.connect() as con:
        choice = db.setting(con, "writer", WRITER)
    if choice != "offline":
        try:
            from google.genai import types
            box = BytesIO()
            with wave.open(box, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
            text = writer.gemini.ask([types.Part.from_bytes(data=box.getvalue(), mime_type="audio/wav"),
                                      f"Write down the words spoken here. The language is probably {writer.LANG[lang]}. Use the letters of that language. "
                                      "Give only the spoken words. If nobody speaks, answer with one dash."], budget=25)
            return "" if text.strip() in ("-", "–", "—") else text.strip(), "Gemini"
        except (writer.NoWriter, ImportError) as e:
            log.info("Whisper listens instead of Gemini: %s", e)
    with _lock:
        if "model" not in _whisper:
            from faster_whisper import WhisperModel
            _whisper["model"] = WhisperModel("small", device="cpu", compute_type="int8")
        parts, _ = _whisper["model"].transcribe(x, language=lang, vad_filter=True)
        return " ".join(p.text.strip() for p in parts).strip(), "Whisper"


def say(text, lang):
    """An MP3 that reads the text aloud. Each text is made once and kept."""
    SPOKEN.mkdir(exist_ok=True)
    path = SPOKEN / f"{hashlib.sha256((VOICES[lang] + text).encode()).hexdigest()[:24]}.mp3"
    if not path.exists():
        import edge_tts
        part = path.with_suffix(f".{threading.get_ident()}.part")
        try:
            asyncio.run(asyncio.wait_for(edge_tts.Communicate(text, VOICES[lang]).save(str(part)), 20))
            if part.stat().st_size < 800:
                raise RuntimeError("empty voice file")
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
    return path
