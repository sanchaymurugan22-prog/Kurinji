"""Is there an animal call in this sound, or only rain, wind or silence?

No trained model is used here, only how the sound is shaped:
an animal call stands out at a few pitches and has gaps, while rain and wind fill every pitch without a pause.
"""
import numpy as np

N, HOP = 1024, 512
LOW, HIGH = 180, 10500          # Hz. Below this is mostly wind, above it there is little left in phone recordings


def _smooth(a, size, axis):
    """Average of the neighbours, along one direction."""
    pad = [(0, 0), (0, 0)]
    pad[axis] = (size // 2 + 1, size // 2)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis)
    n = a.shape[axis]
    return (np.take(c, range(size, size + n), axis) - np.take(c, range(n), axis)) / size


def spectrum(x):
    if len(x) < N:
        x = np.pad(x, (0, N - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, N)[::HOP]
    window = np.hanning(N).astype(np.float32)
    return np.concatenate([np.abs(np.fft.rfft(frames[i:i + 2000] * window, axis=1)) for i in range(0, len(frames), 2000)]).astype(np.float32)


def look(x, rate):
    """Finds the calls. Returns numbers between 0 and 1, and how many calls there are."""
    size = spectrum(x)
    hz = np.fft.rfftfreq(N, 1 / rate)
    size = size[:, (hz >= LOW) & (hz <= HIGH)]
    hz = hz[(hz >= LOW) & (hz <= HIGH)]
    db = 20 * np.log10(_smooth(size, 3, 0) + 1e-5)
    usual = np.percentile(db, 30, axis=0)                       # the steady background at each pitch
    above = db - usual                                          # louder than the background
    around = _smooth(db, 41, 1)                                 # the pitches next to it, at the same moment
    peak = db - around                                          # a narrow pitch, not a wide hiss
    lit = (above > 9) & (peak > 9)
    count = lit.sum(1)
    on = (count >= 2) & (count < lit.shape[1] * .5)
    step = HOP / rate
    gap = max(1, int(.07 / step))                               # join parts of the same call
    edges = np.flatnonzero(np.diff(np.r_[0, on, 0]))
    runs = []
    for a, b in edges.reshape(-1, 2):
        if runs and a - runs[-1][1] <= gap:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    runs = [(a, b) for a, b in runs if b - a >= 2]
    score = np.where(lit, np.minimum(above, peak + 6), 0)
    power = [float(np.percentile(score[a:b].max(1), 70)) for a, b in runs]
    good = [(r, p) for r, p in zip(runs, power) if p > 13]
    active = np.zeros(len(db), bool)
    for (a, b), _ in good:
        active[a:b] = True
    loud = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    strength = float(np.median(sorted((p for _, p in good), reverse=True)[:12])) if good else 0.0
    seconds = sum(b - a for (a, b), _ in good) * step
    clear = float(np.clip((strength - 13) / 17, 0, 1) * np.clip(seconds / .35, .25, 1)) if good else 0.0
    if good:
        line = score[active]
        pitch = float(np.median(hz[line.argmax(1)]))
        length = float(np.median([(b - a) * step for (a, b), _ in good]))
    else:
        pitch = length = 0.0
    # Which 3-second pieces hold the calls. The other pieces show what only the background sounds like.
    piece = int(3 / step)
    parts = [float(active[i:i + piece].mean()) for i in range(0, max(len(active), 1), piece)]
    full = size.mean(0)
    high = hz > 900                                              # one pitch that never stops: insects, or a machine
    steady = float((np.median(db, 0) - _smooth(np.median(db, 0)[None], 41, 1)[0])[high].max())
    flat = float(np.exp(np.mean(np.log(full + 1e-6))) / (full.mean() + 1e-6))
    low = float((size[:, hz < 700] ** 2).sum() / ((size ** 2).sum() + 1e-9))
    return {"calls": len(good), "clear": round(clear, 3), "strength": round(strength, 1), "pitch": round(pitch),
            "length": round(length, 2), "active": round(float(active.mean()), 3), "parts": [round(p, 2) for p in parts],
            "steady": round(steady, 1), "flat": round(flat, 3), "low": round(low, 3), "loud": loud}


def clean(x):
    """Turns the steady background (rain, wind, recorder hiss) down and keeps what changes."""
    if len(x) < N * 4:
        return x
    n, hop = 1024, 256
    window = np.hanning(n + 1)[:-1].astype(np.float32)
    pad = np.pad(x, (n, n + hop))
    frames = np.lib.stride_tricks.sliding_window_view(pad, n)[::hop] * window
    out = np.zeros(len(pad) + n, np.float32)
    weight = np.zeros_like(out)
    S = np.fft.rfft(frames, axis=1).astype(np.complex64)
    size = np.abs(S)
    floor = np.percentile(size[::4], 50, axis=0)
    gain = np.clip((size - 1.6 * floor) / (size + 1e-9), .06, 1).astype(np.float32)
    gain = _smooth(_smooth(gain, 5, 0), 3, 1)
    back = np.fft.irfft(S * gain, n, axis=1).astype(np.float32) * window
    for k in range(4):                                           # every 4th frame does not overlap
        part = back[k::4]
        flat, start = part.reshape(-1), k * hop
        out[start:start + len(flat)] += flat
        weight[start:start + len(flat)] += np.tile(window ** 2, len(part))
    return (out / np.maximum(weight, .5))[n:n + len(x)].astype(np.float32)


def words(s):
    """A short description of an unknown call, from its length and pitch."""
    fast = s["calls"] >= 6 and s["length"] < .35
    if s["pitch"] < 900:
        return "Short, deep calls" if s["length"] < .35 else "A long, deep call"
    if s["pitch"] < 3000:
        return "Short, fast calls" if fast else "A whistle-like call"
    return "Short, high calls" if s["length"] < .35 else "A long, high call"
