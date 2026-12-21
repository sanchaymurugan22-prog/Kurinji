"""Checks every part of Kurinji on this computer, with the real models. Start it with check.bat

It uses its own small database in data/check, so your findings are not touched.
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["KURINJI_DATA"] = str(HERE / "data" / "check")
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

from ai import chat, engine, judge, library, models, signals, voice, writer  # noqa: E402
from backend import chain, db, media  # noqa: E402
from backend.config import FILES, PROJECT  # noqa: E402

library.SAVED = HERE / "data" / "library.npz"
OUT = {"parts": {}, "photos": {}, "sounds": {}, "chat": {}}
CODES = {}
KINDS = {"known": "KNOWN", "new": "MAYBE NEW", "unsure": "NOT SURE", "noise": "NOISE"}


def part(name, work):
    print(f"\n{name} ...", flush=True)
    start = time.time()
    try:
        text, good = str(work() or ""), True
    except Exception as e:
        text, good = f"{type(e).__name__}: {e}"[:400], False
    OUT["parts"][name] = {"ok": good, "text": text, "seconds": round(time.time() - start, 1)}
    print(f"   {'PASS' if good else 'FAIL'}  {text}  ({time.time() - start:.0f} s)", flush=True)


def wake():
    models.models.start()
    state = models.models.state
    bad = [state[k] for k in ("photo_error", "sound_error") if k in state]
    if bad:
        raise RuntimeError("; ".join(bad))
    return f"photos on {state['photo']}, sounds on {state['sound']}"


def one(path, kind, lat=11.41, lon=76.70, at="2026-12-18T07:00"):
    """Runs one file through the same steps as the app."""
    f = {"id": abs(hash(str(path))) % 10 ** 9, "photo": None, "sound": None, "lat": lat, "lon": lon, "taken_at": at}
    copy = FILES / path.name
    copy.write_bytes(path.read_bytes())
    f[kind] = copy.name
    f["quality"] = {kind: media.photo_quality(media.read_photo(copy)) if kind == "photo" else media.sound_quality(media.read_sound(copy))}
    start = time.time()
    seen, codes = engine.look(f)
    with db.connect() as con:
        bank = engine.open_bank(con)
    answer, _, _ = engine.decide(f, seen, codes, bank)
    if codes[kind]:
        CODES[f"{kind}_{path.stem}"] = np.frombuffer(codes[kind], np.float16)
    if codes["back"]:
        CODES[f"back_{path.stem}"] = np.frombuffer(codes["back"], np.float16)
    OUT[kind + "s"][path.name] = {"answer": answer, "seen": seen[kind], "quality": f["quality"], "seconds": round(time.time() - start, 1)}
    best = ", ".join(f"{n} {judge.pc(p)}" for n, p in answer["names"][:2])
    print(f"   {path.name:32s} {KINDS[answer['kind']]:10s} {answer['title'] or 'no name':26s} {best}", flush=True)


def many(kind, folders, ends):
    done, broken = 0, []
    for folder in folders:
        for path in sorted(folder.glob("*")) if folder.exists() else []:
            if path.suffix.lower() in ends:
                try:
                    one(path, kind)
                    done += 1
                except Exception as e:
                    broken.append(f"{path.name}: {type(e).__name__}: {e}"[:200])
                    print(f"   {broken[-1]}", flush=True)
    if broken or not done:
        raise RuntimeError(f"{done} files worked, {len(broken)} did not. {broken[:1]}")
    return f"{done} files"


def rain():
    """Mixes computer-made rain into real calls, to see if the AI stays honest when it is noisy."""
    rng, done = np.random.default_rng(0), []
    for path in sorted((PROJECT / "ML" / "sounds_clean").glob("*.wav"))[:4]:
        x = media.read_sound(path, engine.RATE)[:engine.RATE * 15]
        noise = np.diff(rng.standard_normal(len(x) + 1)).astype(np.float32)
        for name, loud in (("rain", 1.0), ("heavyrain", 2.8)):
            y = x + noise / np.sqrt(np.mean(noise ** 2)) * np.sqrt(np.mean(x ** 2)) * loud
            copy = FILES / f"{path.stem}_{name}.wav"
            engine.write_wav(copy, y / np.abs(y).max() * .9)
            one(copy, "sound")
            done.append(name)
    return f"{len(done)} files"


def ask(text, lang):
    reply = chat.ask(text, lang)
    OUT["chat"][text] = reply
    return f"[{reply['by']}] {reply['text'][:300]} (from: {', '.join(s['title'] for s in reply['sources']) or 'the findings'})"


def speech():
    path = voice.say("நீலகிரி வரையாடு எங்கே வாழ்கிறது?", "ta")
    text, who = voice.hear(path, "ta")
    return f"spoken and heard again by {who}: {text}"


def internet():
    import socket
    for host in ("generativelanguage.googleapis.com", "speech.platform.bing.com", "polygon-amoy.drpc.org"):
        socket.create_connection((host, 443), timeout=8).close()
    return "reached Gemini, the voice service and Polygon"


def whisper():
    """The spare listener, which works without internet."""
    path = voice.say("நீலகிரி வரையாடு எங்கே வாழ்கிறது?", "ta")
    keep, voice.writer.gemini.rest["internet"] = voice.writer.gemini.rest.get("internet", 0), time.time() + 600
    try:
        text, who = voice.hear(path, "ta")
    finally:
        voice.writer.gemini.rest["internet"] = keep
    return f"heard by {who}: {text}"


def spare():
    text, who = writer.write(["FACT\nThe Nilgiri tahr lives on high grassland.", "QUESTION\nWhere does it live?"], "Answer in one short English sentence.", "offline")
    if who != "Offline model":
        raise RuntimeError("the offline model did not answer")
    return text


def polygon():
    w = chain.connect()
    me = chain.wallet(w)
    return f"connected, test wallet has {w.from_wei(w.eth.get_balance(me.address), 'ether'):.4f} test POL"


def ghost_check():
    from ai import ghost
    r = ghost.run(rounds=3, write=False, say=lambda x: None)
    c = r["check"]
    if c["ours"]["accuracy"] < 0.85 or r["plan"]["used"] > r["plan"]["budget"]:
        raise RuntimeError(f"accuracy {c['ours']['accuracy']:.1%}, cost {r['plan']['used']}")
    return (f"CAL test {c['ours']['accuracy']:.1%} right (raw {c['raw']['accuracy']:.1%}), "
            f"field plan {len(r['plan']['sites'])} sites for {r['plan']['used']} of {r['plan']['budget']} units")


if __name__ == "__main__":
    db.start()
    part("1 Wake up the animal AI (about a minute)", wake)
    part("2 Photos", lambda: many("photo", [PROJECT / "ML" / "photos", HERE / "samples"], media.PHOTO))
    part("3 Sounds", lambda: many("sound", [PROJECT / "ML" / "sounds_clean", HERE / "samples"], media.SOUND))
    part("4 Sounds with rain on top", rain)
    part("5 Library (two or three minutes the first time)", lambda: (library.open_library(), f"{len(library._ready['items'])} pieces, meaning search {'on' if library._ready['codes'] is not None else 'OFF'}")[1])
    part("Internet", internet)
    part("6 Chat in English", lambda: ask("Where does the Nilgiri tahr live?", "en"))
    part("7 Chat in Tamil", lambda: ask("யானைகள் ஏன் வழித்தடங்களைப் பயன்படுத்துகின்றன?", "ta"))
    part("8 Voice in Tamil", speech)
    part("9 Whisper (works without internet)", whisper)
    if not os.environ.get("KURINJI_ONLINE"):        # the online computer always has internet, so it has no offline model
        part("10 Offline writer (works without internet)", spare)
    part("11 Polygon", polygon)
    part("12 Ghost population, bonus mission (about a minute)", ghost_check)
    OUT["models"] = {"gemini": getattr(writer.gemini, "models", []), "signals": signals.N}
    (HERE / "data" / "check_result.json").write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    np.savez_compressed(HERE / "data" / "check_codes.npz", **CODES)
    good = sum(p["ok"] for p in OUT["parts"].values())
    print(f"\n{good} of {len(OUT['parts'])} parts passed. The details are saved in Solution\\data\\check_result.json")
