"""Opens photos and sounds, checks them, and draws the sound picture (spectrogram)."""
import hashlib
import struct
import zlib

import av
import numpy as np

RATE = 24000
PHOTO = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
SOUND = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
         ".flac": "audio/flac", ".m4a": "audio/mp4", ".webm": "audio/webm"}
_STOPS = [(0, "081a12"), (.3, "124a33"), (.52, "2b8a5c"), (.7, "8cc46a"), (.85, "f5c451"), (1, "fff6d8")]
_LUT = np.stack([np.interp(np.linspace(0, 1, 256), [s[0] for s in _STOPS],
                           [int(s[1][k:k + 2], 16) for s in _STOPS]) for k in (0, 2, 4)], 1).astype(np.uint8)


class BadFile(ValueError):
    """The file cannot be opened as a photo or a sound."""


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_sound(path, rate=RATE):
    """Any sound file -> one channel of numbers between -1 and 1."""
    try:
        with av.open(str(path)) as box:
            stream = box.streams.audio[0]
            change = av.AudioResampler(format="flt", layout="mono", rate=rate)
            parts = []
            for frame in box.decode(stream):
                parts += [f.to_ndarray().reshape(-1) for f in change.resample(frame)]
            parts += [f.to_ndarray().reshape(-1) for f in change.resample(None)]
    except (av.FFmpegError, IndexError, ValueError, OSError) as e:
        raise BadFile("This sound file cannot be opened.") from e
    x = np.concatenate(parts) if parts else np.zeros(0, np.float32)
    if len(x) < rate // 5:
        raise BadFile("This sound is empty or too short.")
    return x


def read_photo(path):
    """Any photo -> height x width x 3 numbers."""
    try:
        with av.open(str(path)) as box:
            return next(box.decode(box.streams.video[0])).to_ndarray(format="rgb24")
    except (av.FFmpegError, IndexError, StopIteration, ValueError, OSError) as e:
        raise BadFile("This photo cannot be opened.") from e


def write_png(path, rgb):
    h, w, _ = rgb.shape
    raw = np.zeros((h, w * 3 + 1), np.uint8)
    raw[:, 1:] = rgb.reshape(h, -1)

    def part(name, body):
        return struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + part(b"IDAT", zlib.compress(raw.tobytes(), 6)) + part(b"IEND", b""))


def draw_sound(x, path, rate=RATE, width=1200, height=400, top=9000):
    """Sound picture: time goes left to right, high sounds are at the top, loud sounds are bright."""
    n = 1024
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    looks = int(np.clip(len(x) / width / (n / 2), 1, 8))          # look more often inside long recordings
    at = np.linspace(0, len(x) - n, width * looks).astype(int)
    window = np.hanning(n).astype(np.float32)
    size = np.zeros((width, n // 2 + 1), np.float32)
    for s in range(0, len(at), 2048):
        cut = np.abs(np.fft.rfft(x[at[s:s + 2048, None] + np.arange(n)] * window, axis=1))
        np.maximum.at(size, np.arange(s, s + len(cut)) // looks, cut)
    size = size[:, :int(top / rate * n)]
    db = 20 * np.log10(size.T[::-1] + 1e-6)
    low, high = np.percentile(db, 45), np.percentile(db, 99.7)
    db = np.clip((db - low) / max(high - low, 12), 0, 1) ** 1.25
    rows = np.linspace(0, len(db) - 1, height)
    a = rows.astype(int)
    b = np.minimum(a + 1, len(db) - 1)
    db = db[a] + (db[b] - db[a]) * (rows - a)[:, None]
    write_png(path, _LUT[(db * 255).astype(np.uint8)])


def without_place(path):
    """A JPG without its hidden details (EXIF), because phones write the exact GPS spot there."""
    data = path.read_bytes()
    out, at = bytearray(data[:2]), 2
    while at + 4 <= len(data) and data[at] == 0xFF:
        mark, size = data[at + 1], int.from_bytes(data[at + 2:at + 4], "big")
        if mark == 0xDA:
            break
        if mark not in (0xE1, 0xED):              # EXIF, XMP and IPTC live in these two parts
            out += data[at:at + 2 + size]
        at += 2 + size
    return bytes(out + data[at:])


def photo_quality(rgb):
    """How bright and how sharp a photo is. Used to say 'this photo is too poor' honestly."""
    step = max(1, max(rgb.shape[:2]) // 900)
    g = rgb[::step, ::step].mean(2)
    edges = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    light, sharp = float(g.mean()), float(edges.var())
    return {"light": round(light, 1), "sharp": round(sharp, 1), "dark": light < 38, "blurred": sharp < 25,
            "width": rgb.shape[1], "height": rgb.shape[0]}


def sound_quality(x, rate=RATE):
    loud = float(np.sqrt(np.mean(x ** 2)))
    return {"seconds": round(len(x) / rate, 2), "loudness": round(loud, 4), "silent": loud < 0.0008,
            "clipped": bool(np.mean(np.abs(x) > .99) > .001)}
