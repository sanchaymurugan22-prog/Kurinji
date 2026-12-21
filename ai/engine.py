"""The animal AI: looks at one finding, decides, groups the unknown ones, and learns from scientists.

wild_worker.py  the models that look and listen      signals.py  finds calls in a sound without a model
judge.py        the rules for the answer             engine.py   this file, it joins everything and saves it
"""
import json
import logging
import threading
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

from backend import db, media
from backend.config import FILES

from . import judge, signals, species
from .models import NoModels, code, models

log = logging.getLogger("kurinji")
RATE = 32000                             # what BirdNET listens to
SAME = {"photo": .38, "sound": .42}      # codes this close (after centring) belong to one group
TEACH = {"photo": .42, "sound": .46}     # codes this close to a named example get its name
_one = threading.Lock()
_ear = {}


# ---------------------------------------------------------------- what the models see, kept so it is done only once
def write_wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def look(f):
    """Asks the models about the photo and the sound of a finding."""
    with db.connect() as con:
        row = con.execute("SELECT * FROM seen WHERE finding_id=?", (f["id"],)).fetchone()
    old = json.loads(row["data"]) if row else {}
    seen = {"photo": old.get("photo"), "sound": old.get("sound")}
    codes = {"photo": row["photo"] if row else None, "sound": row["sound"] if row else None, "back": row["back"] if row else None}
    errors = []
    if f["photo"] and not seen["photo"]:
        try:
            got = models.photo(FILES / f["photo"])
            best = max(range(len(got["crops"])), key=lambda i: got["crops"][i]["names"][0]["p"] if got["crops"][i]["names"] else 0)
            codes["photo"] = None if got["whole"] else code(got["crops"][best]["code"]).astype(np.float16).tobytes()
            for c in got["crops"]:
                del c["code"]
            seen["photo"] = got
        except NoModels as e:
            errors.append(e)
    if f["sound"] and not seen["sound"]:
        try:
            x = media.read_sound(FILES / f["sound"], RATE)[:RATE * 900]          # the first 15 minutes
            if len(x) < 3 * RATE:
                x = np.pad(x, (0, 3 * RATE - len(x)))
            s = {**signals.look(x, RATE), "seconds": len(x) / RATE}
            temp = FILES / f"part_{f['id']}_ai.wav"
            try:
                write_wav(temp, x)
                got = models.sound(temp)
                top = max((h["p"] for h in got["heard"]), default=0)
                if s["calls"] and top < judge.KNOWN_SOUND:                       # try again with the rain turned down
                    write_wav(temp, signals.clean(x))
                    again = models.sound(temp)
                    if max((h["p"] for h in again["heard"]), default=0) * .9 > top:
                        got["heard"], s["cleaned"] = [{**h, "p": round(h["p"] * .9, 4)} for h in again["heard"]], True
            finally:
                temp.unlink(missing_ok=True)
            all_codes = [code(c) for c in got["codes"]]
            calls, back = mix(all_codes, s["parts"]) if s["calls"] else (None, None)
            s["ear"] = ear(calls if calls is not None else np.mean(all_codes, 0)) if all_codes else None
            codes["sound"] = calls.astype(np.float16).tobytes() if calls is not None else None
            codes["back"] = back.astype(np.float16).tobytes() if back is not None else None
            seen["sound"] = {"heard": got["heard"][:400], "signal": s}
        except NoModels as e:
            errors.append(e)
    if errors and not (seen["photo"] or seen["sound"]):
        raise errors[0]
    with db.connect() as con:
        con.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?,?)", (f["id"], json.dumps(seen), codes["photo"], codes["sound"], codes["back"]))
    return seen, codes


def ear(codes):
    """Our own small model, trained with train.bat: how sure it is that a sound is an animal. None if it is not trained yet."""
    if "w" not in _ear:
        file = Path(__file__).with_name("ear.npz")
        if not file.exists():
            return None
        with np.load(file) as saved:
            _ear.update({k: saved[k] for k in ("w", "b", "middle", "wide")})
    x = codes / (np.linalg.norm(codes) + 1e-9)
    return round(float(1 / (1 + np.exp(-(((x - _ear["middle"]) / _ear["wide"]) @ _ear["w"] + _ear["b"])))), 3)


def mix(codes, parts):
    """One code for the pieces with calls, and one for the pieces with only the background."""
    if not codes:
        return None, None
    parts = np.resize(np.array(parts or [1.0]), len(codes)) if len(parts) != len(codes) else np.array(parts)
    loud = parts >= max(parts.max() * .5, 1e-6)
    quiet = parts < .04
    unit = lambda v: v / (np.linalg.norm(v) + 1e-9)
    calls = unit(np.average([c for c, o in zip(codes, loud) if o], axis=0, weights=parts[loud])) if loud.any() else unit(np.mean(codes, 0))
    back = unit(np.mean([c for c, o in zip(codes, quiet) if o], axis=0)) if quiet.any() else None
    return calls, back


# ---------------------------------------------------------------- codes: alike things are close together
def read_codes(con, part):
    rows = con.execute(f"SELECT s.finding_id id, s.{part} code, s.back back, f.title, f.kind, f.group_name, f.review, f.label, f.place, f.taken_at "
                       f"FROM seen s JOIN findings f ON f.id=s.finding_id WHERE s.{part} IS NOT NULL ORDER BY f.id").fetchall()
    if not rows:
        return [], np.zeros((0, 1), np.float32), 0
    codes = np.stack([np.frombuffer(r["code"], np.float16).astype(np.float32) for r in rows])
    middle = codes.mean(0) if len(codes) >= 8 else start_middle(part, codes.shape[1])
    return rows, centre(codes, middle), middle


def start_middle(part, size):
    """With only a few findings there is no fair average yet, so a saved one is used."""
    file = Path(__file__).with_name("middle.npz")
    if file.exists():
        with np.load(file) as saved:
            if part in saved and len(saved[part]) == size:
                return saved[part].astype(np.float32)
    return 0


def centre(codes, middle):
    """Takes away what all findings have in common, so that only the differences count."""
    codes = codes - middle
    return codes / (np.linalg.norm(codes, axis=-1, keepdims=True) + 1e-9)


def taught(row):
    """The name a person gave to this finding, or None."""
    review = json.loads(row["review"]) if row["review"] else None
    if review:
        return row["title"] if review["answer"] == "name" else None
    return row["label"] if row["label"] not in (None, "Unknown animal", "Noise") else None


def open_bank(con):
    """All codes at once, with the names that people gave."""
    out = {}
    for part in ("photo", "sound"):
        rows, codes, middle = read_codes(con, part)
        names = [taught(r) for r in rows]
        keep = [i for i, n in enumerate(names) if n]
        out[part] = {"ids": np.array([rows[i]["id"] for i in keep]), "names": np.array([names[i] for i in keep]), "codes": codes[keep], "middle": middle}
    return out


def learned(bank, part, finding_id, raw):
    """Compares a finding with everything that people have already named."""
    b = bank[part]
    if raw is None or not len(b["ids"]):
        return None
    me = centre(np.frombuffer(raw, np.float16).astype(np.float32), b["middle"])
    near = b["codes"] @ me
    other = b["ids"] != finding_id                               # never compare it with itself
    score = sorted(((float(np.mean(np.sort(near[other & (b["names"] == n)])[-3:])), n) for n in set(b["names"][other])), reverse=True)
    if not score:
        return None
    best, name = score[0]
    n = int((other & (b["names"] == name)).sum())
    need = TEACH[part] + (0 if n > 1 else .1)                    # one single example has to be closer
    if best < need or (len(score) > 1 and best - score[1][0] < .06):
        return None
    return {"name": str(name), "n": n, "p": round(min(.97, .62 + (best - need) * .9), 3)}


# ---------------------------------------------------------------- one finding
def week(iso):
    if not iso:
        return None
    t = datetime.fromisoformat(iso)
    return (t.month - 1) * 4 + min(4, (t.day - 1) // 7 + 1)                      # BirdNET's year has 48 weeks


def decide(f, seen, codes, bank):
    india, nilgiris = judge.where(f["lat"], f["lon"])
    here = None
    if f["lat"] is not None:
        try:
            here = models.lives(f["lat"], f["lon"], week(f["taken_at"]))
        except NoModels:
            pass
    quality = f["quality"] or {}
    ph = judge.photo(seen["photo"], quality.get("photo", {}), india, learned(bank, "photo", f["id"], codes["photo"]),
                     judge.in_south(f["lat"], f["lon"]), here) if seen["photo"] else None
    so = None
    if seen["sound"]:
        so = judge.sound(seen["sound"]["heard"], seen["sound"]["signal"], quality.get("sound", {}), here, nilgiris,
                         learned(bank, "sound", f["id"], codes["sound"]))
        if seen["sound"]["signal"].get("cleaned") and so["kind"] == "known":
            so["why"].append(judge.r("wave", "The rain was turned down", "The call could be named only after that"))
    return judge.together(ph, so, f, nilgiris, india, here), ph, so


def settle(f, seen, codes, bank):
    """Decides about one finding and saves the answer."""
    a, ph, so = decide(f, seen, codes, bank)
    change = {k: a[k] for k in ("sci", "names", "reasons", "sure")}
    change.update(kind=a["kind"], title=a["title"] or "Unknown", about=None, heard=None, priority={},
                  rare=int(a["kind"] == "new" or species.is_rare(a["title"] or "") or species.is_rare(a["away"] or "")))
    if a["kind"] != "new":
        change["group_name"] = None
    elif f["group_name"]:
        change["title"] = f["group_name"]
    signal = (seen["sound"] or {}).get("signal", {})
    if a["kind"] != "noise" and signal.get("calls"):
        change["heard"] = signal["calls"]
    if seen["photo"]:
        change["boxes"] = [[round(v * 100, 2) for v in b["box"]] for b in seen["photo"]["boxes"] if b["what"] == "animal" and b["sure"] >= .3]
    if a["kind"] == "new":
        change["about"] = signals.words(signal) if a["from"] == "sound" else "An animal with no matching name"
    if a["kind"] == "new" or a["away"]:
        change["priority"] = {"clear": a["clear"], "often": round(min(1, .2 + .04 * signal.get("calls", 0)), 2),
                              "unusual": .9 if a["away"] else round(1 - a["closest"], 2)}
    change["quality"] = {**(f["quality"] or {}), "from": a["from"]}
    change["told"] = None
    if f["review"]:                                              # a scientist's answer is never overwritten
        change = {"names": a["names"], "reasons": a["reasons"], "quality": change["quality"], "told": None}
    with db.connect() as con:
        db.update(con, "findings", f["id"], **change)


def analyse(finding_id, steps, save, alone=True):
    """Steps 3, 4 and 5 for one finding."""
    with _one:
        with db.connect() as con:
            f = db.unpack(con.execute("SELECT * FROM findings WHERE id=?", (finding_id,)).fetchone())
        name, place, similar = steps[2], steps[3], steps[4]
        name.update(state="now", note="" if models.line else "Waking up the animal AI. The first time takes a minute")
        save()
        try:
            seen, codes = look(f)
        except NoModels:
            for s in (name, place, similar):
                s.update(state="wait", note="The animal AI is not running")
            return save()
        name.update(state="done", note="The models have looked at it")
        place.update(state="now")
        save()
        with db.connect() as con:
            bank = open_bank(con)
        settle(f, seen, codes, bank)
        place.update(state="done", note="Place and time were checked" if f["lat"] is not None or f["taken_at"] else "No place or time was given")
        similar.update(state="now")
        save()
        if alone:
            regroup()
        with db.connect() as con:
            now = con.execute("SELECT title, kind, group_name FROM findings WHERE id=?", (finding_id,)).fetchone()
            mates = con.execute("SELECT COUNT(*) FROM findings WHERE group_name=? AND id<>?", (now["group_name"], finding_id)).fetchone()[0] if now["group_name"] else 0
            if f["source"] == "upload" and now["kind"] == "new" and not f["review"] and f["kind"] == "waiting":
                db.alert(con, "spark", f"{now['title']} needs a scientist", "It is clear, but it has no name", f"finding/{finding_id}")
        similar.update(state="done", note="Similar unknown findings were found" if mates else "Compared with all other findings")
        save()


def recheck(only_open=False):
    """Decides again with everything people have named so far. The models are not needed, because what they saw is kept."""
    with _one:
        with db.connect() as con:
            bank = open_bank(con)
            ids = [r[0] for r in con.execute("SELECT f.id FROM findings f JOIN seen s ON s.finding_id=f.id WHERE f.review IS NULL AND f.sample=0" + (
                " AND (f.kind IN ('new','unsure') OR f.reasons LIKE '%Learned from people%')" if only_open else ""))]
        for i in ids:
            with db.connect() as con:
                row, s = (con.execute(q, (i,)).fetchone() for q in ("SELECT * FROM findings WHERE id=?", "SELECT * FROM seen WHERE finding_id=?"))
            if row and s:
                settle(db.unpack(row), json.loads(s["data"]), {k: s[k] for k in ("photo", "sound", "back")}, bank)
        regroup()


# ---------------------------------------------------------------- groups of unknown findings
def regroup():
    """Puts unknown findings that look or sound alike into groups, without using any names."""
    from sklearn.cluster import AgglomerativeClustering
    with db.connect() as con:
        taken = [r[0] for r in con.execute("SELECT DISTINCT group_name FROM findings WHERE group_name IS NOT NULL")]
        number = max([int(t.split()[-1]) for t in taken if t.split()[-1].isdigit()], default=0)
        for part in ("sound", "photo"):
            rows, codes, middle = read_codes(con, part)
            if not rows:
                continue
            where_from = {r["id"]: json.loads(r["quality"]).get("from") for r in con.execute("SELECT id, quality FROM findings WHERE kind='new'")}
            mine = [i for i, r in enumerate(rows) if r["kind"] == "new" and where_from.get(r["id"]) == part]
            if mine:
                x = codes[mine]
                groups = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average", distance_threshold=1 - SAME[part]).fit_predict(x) \
                    if len(mine) > 1 else np.zeros(1, int)
                used = set()
                for g in sorted(set(groups), key=lambda g: -np.sum(groups == g)):
                    members = [mine[i] for i in np.flatnonzero(groups == g)]
                    old = [rows[m]["group_name"] for m in members if rows[m]["group_name"] and rows[m]["group_name"] not in used]
                    if old:
                        label = max(set(old), key=lambda o: (old.count(o), -int(o.split()[-1]) if o.split()[-1].isdigit() else 0))     # keep the name it already had
                    else:
                        number += 1
                        label = f"Unknown {number}"
                    used.add(label)
                    doubt = only_background(rows, codes, members, middle) if part == "sound" else False
                    for m in members:
                        f = db.unpack(con.execute("SELECT * FROM findings WHERE id=?", (rows[m]["id"],)).fetchone())
                        p = f["priority"] or {}
                        if "unusual" in p:
                            p["often"] = round(min(1, .2 + .15 * (len(members) - 1) + .04 * (f["heard"] or 0)), 2)
                        reasons = [x for x in f["reasons"] if x["icon"] not in ("group", "q")]
                        if len(members) > 1:
                            reasons.append(judge.r("group", "{n} findings are alike", "They were grouped without using any name", n=len(members)))
                        if doubt:
                            p["unusual"] = round(p.get("unusual", .5) * .6, 2)
                            reasons.append(judge.r("q", "Be careful with this group", "The rain or the recorder may be what is alike, not the animal"))
                        keep = {} if f["review"] else {"title": label}
                        db.update(con, "findings", f["id"], group_name=label, reasons=reasons, priority=p, **keep)
            for r, xy in zip(rows, spots(codes, part)):
                db.update(con, "findings", r["id"], spot=xy)


def only_background(rows, codes, members, middle):
    """True if the quiet parts of the recordings are as alike as the calls. Then the group may be about rain, not an animal."""
    backs = [np.frombuffer(rows[m]["back"], np.float16).astype(np.float32) for m in members if rows[m]["back"]]
    if len(members) < 3 or len(backs) < 3:
        return False
    near = lambda x: float((x @ x.T)[np.triu_indices(len(x), 1)].mean())
    return near(centre(np.stack(backs), middle)) >= near(codes[members])


def spots(codes, part):
    """A flat picture of the codes: photos on the left, sounds on the right."""
    n = len(codes)
    if n == 1:
        flat = np.array([[.5, .5]])
    elif n < 12:
        u, s, _ = np.linalg.svd(codes - codes.mean(0), full_matrices=False)
        flat = (u * s)[:, :2] if u.shape[1] > 1 else np.c_[u[:, 0], np.zeros(n)]
    else:
        from sklearn.manifold import TSNE
        flat = TSNE(2, perplexity=min(20, (n - 1) / 4), metric="cosine", init="random", random_state=3).fit_transform(codes)
    if n >= 12:
        flat = (flat - flat.min(0)) / np.maximum(np.ptp(flat, 0), 1e-6)
    elif n > 1:                                                  # with few findings, keep real distances: alike things stay close
        flat = .5 + (flat - (flat.min(0) + flat.max(0)) / 2) / max(np.ptp(flat, 0).max(), 1.2)
    left = 100 if part == "photo" else 325
    return [[round(float(left + x * 180), 1), round(float(60 + y * 225), 1)] for x, y in flat]


# ---------------------------------------------------------------- the model test
def agrees(label, name, sci):
    """Is the answer the true animal? Common names and scientific names both count, and so does a newer genus name."""
    truth = judge.nice(label, label)
    if not name and not sci:
        return False
    answer = judge.nice(sci or name, name or sci)
    if truth[0].lower() in (answer[0].lower(), (sci or "").lower()) or truth[1].lower() == (answer[1] or "").lower():
        return True
    ends = [(x or "").lower().split()[-1] for x in (truth[1], sci) if x and len(x.split()) == 2]
    return len(ends) == 2 and len(ends[0]) > 4 and ends[0] == ends[1]


def can_name(f, names):
    """True if the model for this photo or sound has the true animal in its list."""
    sci = judge.nice(f["label"], f["label"])[1].lower()
    for part in ("photo", "sound"):
        if f[part] and (not names[part] or sci in names[part] or any(n.split()[-1] == sci.split()[-1] and len(sci.split()[-1]) > 4 for n in names[part])):
            return True
    return False


def score():
    """Compares answers with the true names in the dataset, in three ways.

    before   the model alone, which always says its best name
    after    Kurinji with all its checks, before any person has named anything
    taught   Kurinji when people have named the other files. A file is never compared with itself.
    """
    try:
        names = models.names()
    except NoModels:
        names = {"photo": set(), "sound": set()}
    with db.connect() as con:
        rows = [db.unpack(r) for r in con.execute("SELECT * FROM findings WHERE label IS NOT NULL AND sample=0 AND kind<>'waiting' AND review IS NULL")]
        fresh = [f for f in rows if f["source"] == "test"]
        rows = fresh or rows                                     # new files, not used to set the rules, make the fairest test
        seen = {r["finding_id"]: r for r in con.execute("SELECT * FROM seen")}
        bank = open_bank(con)
    nobody = {part: {**b, "ids": b["ids"][:0], "names": b["names"][:0], "codes": b["codes"][:0]} for part, b in bank.items()}
    ways = ("before", "after", "taught")
    right = {w: {"known": 0, "unknown": 0, "noise": 0, "wrong": 0} for w in ways}
    n = {"known": 0, "unknown": 0, "noise": 0}
    for f in rows:
        s = seen.get(f["id"])
        if not s:
            continue
        truth = "noise" if f["label"] == "Noise" else "unknown" if f["label"] == "Unknown animal" or not can_name(f, names) else "known"
        n[truth] += 1
        codes = {k: s[k] for k in ("photo", "sound", "back")}
        for way in ways:
            a, ph, so = decide(f, json.loads(s["data"]), codes, bank if way == "taught" else nobody)
            if way == "before":                                  # the best name, and every other animal it was at least 50% sure about
                raw = [x for part in (ph, so) if part for x in part["raw"]]
                kind, ok = "known" if raw else "none", any(agrees(f["label"], name, sci) for name, sci, _ in raw)
            else:
                kind = a["kind"]
                ok = kind == "known" and (agrees(f["label"], a["title"], a["sci"]) or any(agrees(f["label"], x, None) for x in a["also"]))
            if truth == "known":
                good = ok
            elif truth == "noise":
                good = kind in ("noise", "none")
            else:                                                # an animal that the models have never learned
                good = kind == "new" or (way == "taught" and ok)
            right[way][truth] += good
            right[way]["wrong"] += kind == "known" and not ok
    total = sum(n.values())
    show = {w: {**{k: f"{round(right[w][k] / n[k] * 100)}%" for k in n if n[k]}, "wrong": f"{round(right[w]['wrong'] / total * 100)}%"} for w in ways} if total else None
    with db.connect() as con:
        db.set_setting(con, "test", {**show, "n": n, "fresh": bool(fresh)} if show else None)
    return show
