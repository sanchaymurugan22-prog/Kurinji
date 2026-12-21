"""Trains our own small model: is this sound an animal, or only rain, wind, people or a machine?

BirdNET turns each sound into a meaning code (1,280 numbers). Our model learns from those codes.
The sounds are real recordings from ESC-50 in ML/train. Start it with train.bat (about five minutes).
"""
import csv
import io
import json
import os
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["KURINJI_DATA"] = str(HERE / "data" / "check")
sys.path.insert(0, str(HERE))

import warnings  # noqa: E402

import numpy as np  # noqa: E402

warnings.filterwarnings("ignore", category=FutureWarning)

from ai import engine, judge, signals  # noqa: E402
from ai.models import code, models  # noqa: E402
from backend import media  # noqa: E402
from backend.config import FILES, PROJECT  # noqa: E402


def listen():
    """The code and the shape of every training sound."""
    boxes = sorted((PROJECT / "ML" / "train").glob("animal_or_not_*.zip"))
    if not boxes:
        raise SystemExit("The training sounds were not found in ML/train.")
    rows = []
    for box in boxes:
        with zipfile.ZipFile(box) as z:
            have = set(z.namelist())
            rows += [(box, r) for r in csv.DictReader(io.StringIO(z.read("list.csv").decode())) if r["file"] in have]
    x, facts = [], []
    temp, wav = FILES / "part_train.flac", FILES / "part_train_ai.wav"
    print(f"{len(rows)} sounds. Waking up BirdNET ...", flush=True)
    for n, (box, r) in enumerate(rows, 1):
        with zipfile.ZipFile(box) as z:
            temp.write_bytes(z.read(r["file"]))
        sound = media.read_sound(temp, engine.RATE)
        s = {**signals.look(sound, engine.RATE), "seconds": len(sound) / engine.RATE}
        engine.write_wav(wav, sound)
        got = models.sound(wav)
        codes = [code(c) for c in got["codes"]]
        calls, _ = engine.mix(codes, s["parts"]) if s["calls"] else (None, None)
        one = calls if calls is not None else np.mean(codes, 0)
        x.append(one / (np.linalg.norm(one) + 1e-9))
        facts.append({**r, "signal": s, "heard": got["heard"]})
        if n % 20 == 0 or n == len(rows):
            print(f"   {n} of {len(rows)}", flush=True)
    return np.array(x, np.float32), facts


def fit(x, y):
    from sklearn.linear_model import LogisticRegression
    middle, wide = x.mean(0), x.std(0) + 1e-4
    m = LogisticRegression(C=.003, max_iter=3000, class_weight="balanced").fit((x - middle) / wide, y)
    return {"w": m.coef_[0].astype(np.float32), "b": np.float32(m.intercept_[0]), "middle": middle, "wide": wide}


def sure(m, x):
    return 1 / (1 + np.exp(-(((x - m["middle"]) / m["wide"]) @ m["w"] + m["b"])))


def main():
    x, facts = listen()
    y = np.array([int(f["animal"]) for f in facts])
    fold = np.array([int(f["fold"]) for f in facts])
    test = np.zeros(len(y))
    for k in sorted(set(fold)):                                  # five rounds: learn from four parts, test on the fifth
        test[fold == k] = sure(fit(x[fold != k], y[fold != k]), x[fold == k])
    right = (test > .5) == y

    def noise(ear):
        """How many noise sounds does all of Kurinji call an animal, with and without our model?"""
        bad = lost = 0
        for f, t, p in zip(facts, y, test):
            a = judge.sound(f["heard"], {**f["signal"], "ear": float(p) if ear else None}, {}, None, None)
            bad += t == 0 and a["kind"] in ("new", "known")
            lost += t == 1 and a["kind"] == "noise"
        return {"noise_called_animal": f"{bad} of {int((y == 0).sum())}", "animals_lost_as_noise": f"{lost} of {int(y.sum())}"}

    result = {"sounds": len(y), "right": f"{right.mean() * 100:.1f}%", "animals_right": f"{right[y == 1].mean() * 100:.1f}%", "noise_right": f"{right[y == 0].mean() * 100:.1f}%",
              "kurinji_without_it": noise(False), "kurinji_with_it": noise(True),
              "by_kind": {s: f"{int(right[[f['sound'] == s for f in facts]].sum())}/{sum(f['sound'] == s for f in facts)}" for s in sorted({f["sound"] for f in facts})}}
    np.savez_compressed(HERE / "ai" / "ear.npz", **fit(x, y))
    (HERE / "ai" / "ear.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    np.savez_compressed(HERE / "data" / "train_codes.npz", x=x.astype(np.float16), y=y, fold=fold)
    print("\nOur model was tested on sounds that it had not learned from:")
    print(f"   Right answers: {result['right']}  (animals {result['animals_right']}, noise {result['noise_right']})")
    print(f"   Without it: {result['kurinji_without_it']}")
    print(f"   With it:    {result['kurinji_with_it']}")
    print("\nDone. The model is saved in Solution\\ai\\ear.npz")


if __name__ == "__main__":
    main()
