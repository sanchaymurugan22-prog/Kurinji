"""The Ghost Population (bonus mission): what is really disappearing, and what is only no longer being detected.

How it works, in short:
1. Clean   - fix spaces, capitals, repeated rows, impossible numbers and gaps in the six files.
2. Ears    - learn from the CAL sites how often a camera or recorder catches an animal that is there,
             and how often it reports one that is not there (false alarm). This depends on the minutes it
             really worked, noise, rain, blockage, firmware, time of day and the animal.
3. Forest  - learn from the CAL sites how habitat (tree cover, damage, water) makes an animal stay, leave or arrive.
4. Truth   - for every site, animal and wave, combine 2 and 3 over all four waves (W0-W3) and get the chance
             that the animal is really there. Every one of the 16 possible histories is scored, so the chance of a
             real loss (there in W0, gone in W3) is exact.
5. Doubt   - refit everything on resampled CAL sites many times, which gives a range for every chance.
6. Plan    - choose the field visits that fix the most likely mistakes, within 30 units, at least 2 per region.

Only numpy and scikit-learn are used, so everything runs without internet.
The BLIND sites never see an answer: the answers of the CAL sites are the only ones read.
"""
import csv
import hashlib
import io
import json
import math
import time
import zipfile
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "bonus" / "data"
OUT = ROOT / "bonus" / "results"
WAVES = ["W0", "W1", "W2", "W3"]
REGIONS = ["NORTH", "CENTRAL", "SOUTH"]
BUDGET, LEAST = 30, 2
SPLITS, ROUNDS = 5, 30
FILES = ["sites", "species", "surveys", "detector_outputs", "habitat_by_wave", "reference_occupancy"]
# What a detector reported, as one of six kinds
SEEN, NOTSEEN_LOW, NOTSEEN_MID, NOTSEEN_HIGH, LOST_EVENTS, LOST = range(6)
KINDS = ["Detected", "Not detected, low score", "Not detected, middle score", "Not detected, high score",
         "Answer missing, but events were counted", "Answer missing"]


# ---------------------------------------------------------------- 1. clean
def _read(name, folder):
    """Reads one file from the folder, or from the organisers' zip if it is there instead."""
    path = folder / f"{name}.csv"
    if path.exists():
        return list(csv.DictReader(path.open(encoding="utf-8-sig")))
    for z in folder.glob("*.zip"):
        with zipfile.ZipFile(z) as box:
            hit = [n for n in box.namelist() if n.endswith(f"{name}.csv")]
            if hit:
                return list(csv.DictReader(io.TextIOWrapper(box.open(hit[0]), encoding="utf-8-sig")))
    raise FileNotFoundError(f"{name}.csv is not in {folder}")


def _id(x):
    x = (x or "").strip().upper()
    return None if x in ("", "NA", "NAN", "NONE", "NULL") else x


def _num(x):
    try:
        v = float(str(x).strip())
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


class Fixes:
    """Counts every fix, so the screen can show what was wrong in the data."""
    def __init__(self):
        self.n = {}

    def add(self, what, k=1):
        if k:
            self.n[what] = self.n.get(what, 0) + k


def clean(folder=DATA):
    fix = Fixes()
    raw = {n: _read(n, folder) for n in FILES}
    fix.add("Rows read", sum(len(v) for v in raw.values()))

    species = {}
    for r in raw["species"]:
        sid = _id(r["species_id"])
        species[sid] = {"id": sid, "guild": r["guild"].strip(), "audio": _num(r["audio_suitability"]),
                        "camera": _num(r["camera_suitability"]), "weight": int(_num(r["conservation_weight"]) or 1)}
    sites = {}
    for r in raw["sites"]:
        sid = _id(r["site_id"])
        sites[sid] = {"id": sid, "region": _id(r["region"]), "elevation": _num(r["elevation_m"]),
                      "canopy0": _num(r["initial_canopy"]), "isolation": _num(r["initial_isolation"]),
                      "cost": int(_num(r["audit_cost"]) or 1)}

    # surveys: spaces and capitals, repeated rows, numbers outside their range, gaps
    surveys, seen_rows = {}, set()
    for r in raw["surveys"]:
        key = tuple((v or "").strip().lower() for v in r.values())
        if key in seen_rows:
            fix.add("Repeated survey rows removed")
            continue
        seen_rows.add(key)
        sid, site, wave = _id(r["survey_id"]), _id(r["site_id"]), _id(r["wave"])
        if r["site_id"] != site or r["wave"] != wave or r["survey_id"] != sid:
            fix.add("Site, wave or survey names with spaces or small letters fixed")
        if site not in sites or wave not in WAVES:
            fix.add("Surveys of unknown sites or waves left out")
            continue
        mod, tod, fw = r["modality"].strip().lower(), r["time_of_day"].strip().lower(), _id(r["firmware"])
        if r["modality"] != mod or r["time_of_day"] != tod or r["firmware"] != fw:
            fix.add("Modality, time or firmware written differently fixed")
        sched, act = _num(r["scheduled_minutes"]), _num(r["active_minutes"])
        if act is not None and (act < 0 or act > sched):
            fix.add("Working minutes below 0 or above the plan corrected")
            act = None if act < 0 else sched
        v = {"id": sid, "site": site, "wave": wave, "mod": mod, "tod": tod, "fw": fw, "sched": sched, "act": act}
        for k, col in (("noise", "noise_index"), ("block", "obstruction_index"), ("rain", "rain_index")):
            x = _num(r[col])
            if x is not None and not 0 <= x <= 1:
                fix.add("Noise, rain or blockage outside 0-1 corrected")
                x = min(max(x, 0.0), 1.0)
            v[k] = x
        surveys[sid] = v
    # gaps: the middle value of the same kind of machine
    for k in ("act", "noise", "block", "rain"):
        for mod in ("audio", "camera"):
            have = [s[k] for s in surveys.values() if s["mod"] == mod and s[k] is not None]
            mid = float(np.median(have))
            for s in surveys.values():
                if s["mod"] == mod and s[k] is None:
                    s[k] = mid
                    fix.add("Missing working minutes, noise, rain or blockage filled")

    # detector outputs
    det, pairs = {}, set()
    for r in raw["detector_outputs"]:
        sid, sp = _id(r["survey_id"]), _id(r["species_id"])
        if sid not in surveys or sp not in species:
            fix.add("Detections of unknown surveys or animals left out")
            continue
        if (sid, sp) in pairs:
            fix.add("Repeated detection rows removed")
            continue
        pairs.add((sid, sp))
        said = (r["reported_detection"] or "").strip().lower()
        hit = {"1": 1, "0": 0, "true": 1, "false": 0, "yes": 1, "no": 0}.get(said)
        if said in ("true", "false"):
            fix.add("Detections written as true/false changed to 1/0")
        score, events = _num(r["model_score"]), _num(r["event_count"])
        if score is not None and not 0 <= score <= 1:
            fix.add("Model scores outside 0-1 corrected")
            score = min(max(score, 0.0), 1.0)
        if events is not None and events < 0:
            fix.add("Negative event counts removed")
            events = None
        if hit is None:
            fix.add("Missing detection answers")
            kind = LOST_EVENTS if events and events > 0 else LOST
        elif hit:
            kind = SEEN
        else:
            s = 0.15 if score is None else score
            kind = NOTSEEN_LOW if s < 0.2 else NOTSEEN_MID if s < 0.4 else NOTSEEN_HIGH
        det[(sid, sp)] = kind

    # habitat per wave: repeated rows, outside 0-1, gaps from the nearest wave of the same site
    hab, cols = {}, ["canopy_fraction", "fragmentation", "disturbance_index", "water_availability"]
    for r in raw["habitat_by_wave"]:
        site, wave = _id(r["site_id"]), _id(r["wave"])
        if (site, wave) in hab:
            fix.add("Repeated habitat rows removed")
            continue
        vals = []
        for c in cols:
            x = _num(r[c])
            if x is not None and not 0 <= x <= 1:
                fix.add("Habitat values outside 0-1 corrected")
                x = min(max(x, 0.0), 1.0)
            vals.append(x)
        hab[(site, wave)] = vals
    mids = [float(np.median([v[i] for v in hab.values() if v[i] is not None])) for i in range(4)]
    for site in sites:
        for w, wave in enumerate(WAVES):
            if (site, wave) not in hab:
                fix.add("Missing habitat rows filled")
                hab[(site, wave)] = [None] * 4
            for i in range(4):
                if hab[(site, wave)][i] is None:
                    fix.add("Missing habitat values filled")
                    near = sorted(range(4), key=lambda j: (abs(j - w), j))
                    got = [hab.get((site, WAVES[j]), [None] * 4)[i] for j in near if j != w]
                    got = [g for g in got if g is not None]
                    hab[(site, wave)][i] = got[0] if got else (sites[site]["canopy0"] if i == 0 else mids[i])

    truth = {}
    for r in raw["reference_occupancy"]:
        truth[(_id(r["site_id"]), _id(r["species_id"]), _id(r["wave"]))] = int(_num(r["occupied"]))
    cal = sorted({k[0] for k in truth})
    blind = sorted(set(sites) - set(cal))
    return {"species": species, "sites": sites, "surveys": surveys, "det": det, "hab": hab, "truth": truth,
            "cal": cal, "blind": blind, "fixes": fix.n}


# ---------------------------------------------------------------- 2. the ears: how detectors catch and miss
SP_ORDER = [f"SP{i:02d}" for i in range(1, 11)]


def ear_features(d, s, sp):
    """What makes a detector catch or miss: minutes it worked, noise, rain, blockage, firmware, time, the animal."""
    a = 1.0 if s["mod"] == "audio" else 0.0
    use = d["species"][sp]["audio" if a else "camera"]
    share = s["act"] / s["sched"] if s["sched"] else 0.0
    one = [0.0] * 20
    i = SP_ORDER.index(sp) if sp in SP_ORDER else 0
    one[i * 2 + int(a)] = 1.0
    return [a, math.log1p(s["act"]), share, 1.0 if s["act"] <= 0 else 0.0, s["noise"], s["block"], s["rain"],
            1.0 if s["fw"] == "F2" else 0.0, 1.0 if s["tod"] == "dawn" else 0.0, 1.0 if s["tod"] == "night" else 0.0,
            use, use * share, a * s["noise"], (1 - a) * s["block"], *one]


def visits(d):
    """All detector answers, grouped by site, animal and wave."""
    out = {}
    for (sid, sp), kind in d["det"].items():
        s = d["surveys"][sid]
        out.setdefault((s["site"], sp, s["wave"]), []).append((ear_features(d, s, sp), kind))
    return out


class Ears:
    """For an animal that is there, and one that is not: the chance of each of the six kinds of answer."""
    def fit(self, groups, truth, sites):
        X, y, occ = [], [], []
        for (site, sp, wave), rows in groups.items():
            if site in sites and (site, sp, wave) in truth:
                for f, k in rows:
                    X.append(f); y.append(k); occ.append(truth[(site, sp, wave)])
        X, y, occ = np.array(X), np.array(y), np.array(occ)
        self.m = {}
        for state in (0, 1):
            m = LogisticRegression(C=1.0, max_iter=2000)
            m.fit(X[occ == state], y[occ == state])
            self.m[state] = m
        return self

    def loglik(self, rows):
        """log P(all answers of one site-animal-wave | there) and | not there."""
        if not rows:
            return 0.0, 0.0
        X = np.array([f for f, _ in rows]); k = np.array([k for _, k in rows])
        out = []
        for state in (0, 1):
            m = self.m[state]
            p = np.full((len(X), 6), 1e-6)
            p[:, m.classes_] = m.predict_proba(X)
            out.append(float(np.log(np.clip(p[np.arange(len(k)), k], 1e-6, 1)).sum()))
        return out[1], out[0]


# ---------------------------------------------------------------- 3. the forest: staying, leaving, arriving
def forest_features(d, site, sp, w):
    s, h = d["sites"][site], d["hab"][(site, WAVES[w])]
    before = d["hab"][(site, WAVES[max(w - 1, 0)])]
    one = [1.0 if sp == x else 0.0 for x in SP_ORDER]
    reg = [1.0 if s["region"] == r else 0.0 for r in REGIONS[1:]]
    return [*h, h[0] - before[0], h[2] - before[2], (s["elevation"] - 1300) / 400, s["isolation"], *reg,
            h[0] * d["species"][sp]["weight"] / 4, *one]


class Forest:
    """Chance an animal is there at the start (W0), stays when it was there, or arrives when it was not."""
    def fit(self, d, sites):
        start, stay, come = ([], []), ([], []), ([], [])
        for site in sites:
            for sp in SP_ORDER:
                t = [d["truth"].get((site, sp, w)) for w in WAVES]
                if None in t:
                    continue
                start[0].append(forest_features(d, site, sp, 0)); start[1].append(t[0])
                for w in range(1, 4):
                    box = stay if t[w - 1] else come
                    box[0].append(forest_features(d, site, sp, w)); box[1].append(t[w])
        self.m = [self._one(*start), self._one(*stay), self._one(*come)]
        return self

    @staticmethod
    def _one(X, y):
        y = np.array(y)
        if len(set(y)) < 2:
            return float(y.mean()) if len(y) else 0.5
        return LogisticRegression(C=0.5, max_iter=2000).fit(np.array(X), y)

    @staticmethod
    def _p(m, f):
        return m if isinstance(m, float) else float(m.predict_proba(np.array([f]))[0, 1])

    def chances(self, d, site, sp):
        """[start], then [stay, arrive] for W1, W2, W3."""
        f = [forest_features(d, site, sp, w) for w in range(4)]
        return self._p(self.m[0], f[0]), [(self._p(self.m[1], f[w]), self._p(self.m[2], f[w])) for w in range(1, 4)]


# ---------------------------------------------------------------- 4. the truth: all 16 histories
PATHS = np.array([[(p >> (3 - w)) & 1 for w in range(4)] for p in range(16)])


def histories(start, moves, ll):
    """Chance of each of the 16 histories (there / not there in W0..W3), given the forest and the detectors."""
    logp = np.zeros(16)
    for i, path in enumerate(PATHS):
        lp = math.log(max(start if path[0] else 1 - start, 1e-9))
        for w in range(1, 4):
            stay, come = moves[w - 1]
            q = stay if path[w - 1] else come
            lp += math.log(max(q if path[w] else 1 - q, 1e-9))
        lp += sum(ll[w][0] if path[w] else ll[w][1] for w in range(4))
        logp[i] = lp
    p = np.exp(logp - logp.max())
    return p / p.sum()


def solve(d, groups, ears, forest, sites):
    """For each site and animal: chance there in each wave, chance of a real loss and a real gain W0 to W3."""
    out = {}
    for site in sites:
        for sp in SP_ORDER:
            ll = [ears.loglik(groups.get((site, sp, w), [])) for w in WAVES]
            start, moves = forest.chances(d, site, sp)
            h = histories(start, moves, ll)
            there = PATHS.T @ h
            loss = float(h[(PATHS[:, 0] == 1) & (PATHS[:, 3] == 0)].sum())
            gain = float(h[(PATHS[:, 0] == 0) & (PATHS[:, 3] == 1)].sum())
            out[(site, sp)] = {"there": there.tolist(), "loss": loss, "gain": gain}
    return out


def naive(groups, site, sp):
    """What the raw data seems to say: was it detected at least once in the wave?"""
    out = []
    for w in WAVES:
        rows = groups.get((site, sp, w), [])
        out.append(int(any(k == SEEN for _, k in rows)) if rows else None)
    return out


def effort(d, site, wave):
    """Minutes the machines really worked at a site in a wave, and the share on the new firmware."""
    ss = [s for s in d["surveys"].values() if s["site"] == site and s["wave"] == wave]
    return sum(s["act"] for s in ss), (sum(s["fw"] == "F2" for s in ss) / len(ss) if ss else 0.0)


# ---------------------------------------------------------------- 5. labels
def label(r, raw):
    """Real loss, ghost (looks lost but is still there), false increase, real gain, not sure, or steady."""
    first, last = raw[0], raw[3]
    looks_lost, looks_new = first == 1 and last == 0, first == 0 and last == 1
    p3 = r["there"][3]
    if r["loss"] >= 0.6:
        return "real_loss"
    if r["gain"] >= 0.6:
        return "real_gain"
    if looks_lost and r["loss"] < 0.3 and p3 >= 0.5:
        return "ghost"
    if looks_new and r["gain"] < 0.3 and p3 < 0.5:
        return "false_gain"
    if looks_lost or looks_new or 0.3 <= r["loss"] < 0.6 or 0.3 <= r["gain"] < 0.6:
        return "unsure"
    return "steady_there" if p3 >= 0.5 else "steady_absent"


LABELS = {"real_loss": "Real loss", "ghost": "Ghost: looks lost, still there", "false_gain": "False increase",
          "real_gain": "Real gain", "unsure": "Not sure yet", "steady_there": "Still there", "steady_absent": "Not there"}


# ---------------------------------------------------------------- 6. the field plan
def plan(d, sites, value, budget=BUDGET, least=LEAST):
    """The visits that fix the most likely mistakes. Exact: every region is solved as a small knapsack,
    with at least `least` sites, and then the best mix of the three regions is chosen."""
    best_by_region = {}
    for reg in REGIONS:
        mine = [s for s in sites if d["sites"][s]["region"] == reg]
        # table[n][c] = best value with n sites (n capped at least) and total cost c
        NEG = -1e18
        table = [[(NEG, ()) for _ in range(budget + 1)] for _ in range(least + 1)]
        table[0][0] = (0.0, ())
        for s in mine:
            cost, v = d["sites"][s]["cost"], value[s]
            new = [row[:] for row in table]
            for n in range(least + 1):
                for c in range(budget + 1 - cost):
                    if table[n][c][0] > NEG:
                        n2 = min(n + 1, least)
                        cand = (table[n][c][0] + v, table[n][c][1] + (s,))
                        if cand[0] > new[n2][c + cost][0]:
                            new[n2][c + cost] = cand
            table = new
        best_by_region[reg] = table[least]
    best = (-1.0, ())
    for c1 in range(budget + 1):
        for c2 in range(budget + 1 - c1):
            for c3 in range(budget + 1 - c1 - c2):
                a, b, c = best_by_region["NORTH"][c1], best_by_region["CENTRAL"][c2], best_by_region["SOUTH"][c3]
                if min(a[0], b[0], c[0]) < -1e17:
                    continue
                total = a[0] + b[0] + c[0]
                if total > best[0]:
                    best = (total, a[1] + b[1] + c[1])
    return list(best[1])


def mistakes(d, r_site):
    """Value of visiting a site: the weighted chance that our answer for it is wrong (now, and for the loss)."""
    v = 0.0
    for sp, r in r_site.items():
        w = d["species"][sp]["weight"]
        v += w * (min(r["there"][3], 1 - r["there"][3]) + min(r["loss"], 1 - r["loss"]))
    return v


# ---------------------------------------------------------------- 7. testing on the CAL sites
def test(d, groups, splits=SPLITS):
    """CAL sites are split in 5. Each part is answered by a model that never saw its answers."""
    order = sorted(d["cal"], key=lambda s: (d["sites"][s]["region"], hashlib.md5(s.encode()).hexdigest()))
    parts = [order[i::splits] for i in range(splits)]
    got = {}
    for part in parts:
        learn = [s for s in d["cal"] if s not in part]
        ears, forest = Ears().fit(groups, d["truth"], set(learn)), Forest().fit(d, learn)
        got.update(solve(d, groups, ears, forest, part))
    y, p, raw_y, raw_p, fp_y, fp_p = [], [], [], [], [], []
    loss_y, loss_p, look_lost, labels = [], [], [], {}
    for (site, sp), r in got.items():
        raw = naive(groups, site, sp)
        t = [d["truth"][(site, sp, w)] for w in WAVES]
        for w in range(4):
            y.append(t[w]); p.append(r["there"][w])
            if raw[w] is not None:
                raw_y.append(t[w]); raw_p.append(raw[w])
        loss_y.append(int(t[0] == 1 and t[3] == 0)); loss_p.append(r["loss"])
        look_lost.append(int(raw[0] == 1 and raw[3] == 0))
        lab = label(r, raw)
        labels.setdefault(lab, [0, 0])
        labels[lab][0] += 1
        if lab == "unsure":
            continue
        labels[lab][1] += int({"real_loss": t[0] == 1 and t[3] == 0, "real_gain": t[0] == 0 and t[3] == 1,
                               "ghost": t[3] == 1, "false_gain": t[3] == 0, "steady_there": t[3] == 1,
                               "steady_absent": t[3] == 0}.get(lab, True))
    y, p, loss_y, loss_p, look_lost = map(np.array, (y, p, loss_y, loss_p, look_lost))
    raw_y, raw_p = np.array(raw_y), np.array(raw_p)
    pred_loss = loss_p >= 0.5

    def pr(yy, pp):
        tp = int((yy & pp).sum())
        return {"precision": tp / max(int(pp.sum()), 1), "recall": tp / max(int(yy.sum()), 1), "flagged": int(pp.sum())}

    return {
        "cells": int(len(y)),
        "ours": {"accuracy": float(((p >= 0.5) == y).mean()), "auc": float(roc_auc_score(y, p)),
                 "brier": float(((p - y) ** 2).mean())},
        "raw": {"accuracy": float((raw_p == raw_y).mean()), "missed_there": float(((raw_p == 0) & (raw_y == 1)).sum() / max((raw_y == 1).sum(), 1)),
                "false_there": float(((raw_p == 1) & (raw_y == 0)).sum() / max((raw_y == 0).sum(), 1))},
        "losses": {"true": int(loss_y.sum()), "ours": pr(loss_y.astype(bool), pred_loss), "raw": pr(loss_y.astype(bool), look_lost.astype(bool)),
                   "auc": float(roc_auc_score(loss_y, loss_p)) if 0 < loss_y.sum() < len(loss_y) else None},
        "labels": {k: {"count": v[0], "right": None if k == "unsure" else v[1]} for k, v in labels.items()},
        "calibration": [{"from": i / 5, "to": (i + 1) / 5, "said": float(p[(p >= i / 5) & (p < (i + 1) / 5 + (i == 4))].mean()) if ((p >= i / 5) & (p < (i + 1) / 5 + (i == 4))).any() else None,
                         "true": float(y[(p >= i / 5) & (p < (i + 1) / 5 + (i == 4))].mean()) if ((p >= i / 5) & (p < (i + 1) / 5 + (i == 4))).any() else None,
                         "n": int(((p >= i / 5) & (p < (i + 1) / 5 + (i == 4))).sum())} for i in range(5)],
    }


# ---------------------------------------------------------------- run everything
def run(folder=DATA, rounds=ROUNDS, write=True, say=print):
    t0 = time.time()
    d = clean(folder)
    groups = visits(d)
    say(f"Cleaned: {len(d['surveys'])} surveys, {len(d['det'])} detector answers, {len(d['cal'])} CAL and {len(d['blind'])} BLIND sites")
    check = test(d, groups)
    say(f"Test on CAL sites: accuracy {check['ours']['accuracy']:.1%} (raw data {check['raw']['accuracy']:.1%})")

    every = list(d["sites"])
    ears, forest = Ears().fit(groups, d["truth"], set(d["cal"])), Forest().fit(d, d["cal"])
    main = solve(d, groups, ears, forest, every)
    # doubt: refit on resampled CAL sites (the same number per region)
    rng = np.random.default_rng(26)
    draws = {k: [] for k in main}
    by_region = {r: [s for s in d["cal"] if d["sites"][s]["region"] == r] for r in REGIONS}
    for i in range(rounds):
        pick = [s for r in REGIONS for s in rng.choice(by_region[r], len(by_region[r]), replace=True)]
        names = {f"{s}#{j}": s for j, s in enumerate(pick)}
        # a site picked twice is used twice: copies get their own names
        d2 = dict(d, sites={**d["sites"], **{n: d["sites"][s] for n, s in names.items()}},
                  hab={**d["hab"], **{(n, w): d["hab"][(s, w)] for n, s in names.items() for w in WAVES}},
                  truth={**d["truth"], **{(n, sp, w): d["truth"][(s, sp, w)] for n, s in names.items() for sp in SP_ORDER for w in WAVES}})
        g2 = {**groups, **{(n, sp, w): groups.get((s, sp, w), []) for n, s in names.items() for sp in SP_ORDER for w in WAVES}}
        e2, f2 = Ears().fit(g2, d2["truth"], set(names)), Forest().fit(d2, list(names))
        for k, r in solve(d, groups, e2, f2, every).items():
            draws[k].append([*r["there"], r["loss"], r["gain"]])
        say(f"Doubt round {i + 1} of {rounds}")

    cells, per_site = [], {}
    for (site, sp), r in main.items():
        a = np.array(draws[(site, sp)])
        lo, hi = np.percentile(a, 5, axis=0), np.percentile(a, 95, axis=0)
        raw = naive(groups, site, sp)
        lab = label(r, raw)
        cell = {"site": site, "species": sp, "set": "CAL" if site in d["cal"] else "BLIND", "region": d["sites"][site]["region"],
                "there": [round(x, 4) for x in r["there"]], "low": [round(float(x), 4) for x in lo[:4]], "high": [round(float(x), 4) for x in hi[:4]],
                "loss": round(r["loss"], 4), "loss_range": [round(float(lo[4]), 4), round(float(hi[4]), 4)],
                "gain": round(r["gain"], 4), "gain_range": [round(float(lo[5]), 4), round(float(hi[5]), 4)],
                "raw": raw, "label": lab}
        cells.append(cell)
        per_site.setdefault(site, {})[sp] = r

    value = {s: mistakes(d, per_site[s]) for s in every}
    trip = plan(d, d["blind"], value)
    sites_out = []
    for s in every:
        info, mine = d["sites"][s], [c for c in cells if c["site"] == s]
        mins = [effort(d, s, w) for w in WAVES]
        sites_out.append({"site": s, "region": info["region"], "set": "CAL" if s in d["cal"] else "BLIND", "cost": info["cost"],
                          "elevation": info["elevation"], "value": round(value[s], 3), "visit": s in trip,
                          "losses": sum(c["label"] == "real_loss" for c in mine), "ghosts": sum(c["label"] == "ghost" for c in mine),
                          "false_gains": sum(c["label"] == "false_gain" for c in mine), "unsure": sum(c["label"] == "unsure" for c in mine),
                          "minutes": [round(m) for m, _ in mins], "new_firmware": [round(f, 2) for _, f in mins],
                          "canopy": [round(d["hab"][(s, w)][0], 3) for w in WAVES], "disturbance": [round(d["hab"][(s, w)][2], 3) for w in WAVES]})

    # regions: what the raw data says against what is really there, per wave
    regions = []
    for reg in REGIONS:
        mine = [c for c in cells if c["region"] == reg]
        ss = [s for s in sites_out if s["region"] == reg]
        n = len(ss)
        raw_rich = [sum(c["raw"][w] or 0 for c in mine) / n for w in range(4)]
        real = [sum(c["there"][w] for c in mine) / n for w in range(4)]
        lo = [sum(c["low"][w] for c in mine) / n for w in range(4)]
        hi = [sum(c["high"][w] for c in mine) / n for w in range(4)]
        weight = sum(d["species"][c["species"]]["weight"] * c["loss"] for c in mine) / n
        doubt = sum(s["value"] for s in ss) / n
        regions.append({"region": reg, "sites": n, "raw": [round(x, 2) for x in raw_rich], "real": [round(x, 2) for x in real],
                        "low": [round(x, 2) for x in lo], "high": [round(x, 2) for x in hi],
                        "loss_risk": round(weight, 3), "doubt": round(doubt, 3),
                        "losses": sum(c["label"] == "real_loss" for c in mine), "ghosts": sum(c["label"] == "ghost" for c in mine),
                        "false_gains": sum(c["label"] == "false_gain" for c in mine)})
    for r in regions:
        r["priority"] = round(r["loss_risk"] / max(x["loss_risk"] for x in regions) + r["doubt"] / max(x["doubt"] for x in regions), 3)
    for i, r in enumerate(sorted(regions, key=lambda r: -r["priority"])):
        r["rank"] = i + 1

    species_out = []
    for sp in SP_ORDER:
        info, mine = d["species"][sp], [c for c in cells if c["species"] == sp]
        species_out.append({"species": sp, "guild": info["guild"], "weight": info["weight"],
                            "raw": [sum(c["raw"][w] or 0 for c in mine) for w in range(4)],
                            "real": [round(sum(c["there"][w] for c in mine), 1) for w in range(4)],
                            "losses": sum(c["label"] == "real_loss" for c in mine), "ghosts": sum(c["label"] == "ghost" for c in mine),
                            "false_gains": sum(c["label"] == "false_gain" for c in mine)})

    # why detections fall or rise: the machines changed, measured from the data itself
    why = []
    for w in WAVES:
        ss = [s for s in d["surveys"].values() if s["wave"] == w]
        why.append({"wave": w, "off": round(sum(s["act"] <= 0 for s in ss) / len(ss), 3), "minutes": round(float(np.mean([s["act"] for s in ss])), 1),
                    "new_firmware": round(sum(s["fw"] == "F2" for s in ss) / len(ss), 3),
                    "canopy": round(float(np.mean([d["hab"][(s, w)][0] for s in d["sites"]])), 3)})
    rate = {}
    for (site, sp, w), rows in groups.items():
        if (site, sp, w) in d["truth"]:
            for f, k in rows:
                key = ("F2" if f[7] else "F1", d["truth"][(site, sp, w)])
                rate.setdefault(key, [0, 0]); rate[key][0] += k == SEEN; rate[key][1] += 1
    machines = {f"{fw}_{'there' if t else 'absent'}": round(a / b, 3) for (fw, t), (a, b) in rate.items()}

    total = sum(d["sites"][s]["cost"] for s in trip)
    result = {
        "made": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.time() - t0),
        "data": {"sites": len(d["sites"]), "cal": len(d["cal"]), "blind": len(d["blind"]), "species": len(d["species"]),
                 "surveys": len(d["surveys"]), "answers": len(d["det"]), "fixes": d["fixes"]},
        "check": check, "regions": regions, "species": species_out, "waves": why, "machines": machines,
        "plan": {"budget": BUDGET, "least": LEAST, "used": total, "sites": trip,
                 "value": round(sum(value[s] for s in trip), 3), "per_region": {r: [s for s in trip if d["sites"][s]["region"] == r] for r in REGIONS}},
        "sites": sites_out, "cells": cells, "labels": LABELS, "rounds": rounds,
    }
    result["fingerprint"] = hashlib.sha256(json.dumps({k: result[k] for k in ("cells", "plan")}, sort_keys=True).encode()).hexdigest()
    if write:
        save(result)
    say(f"Done in {result['seconds']} s")
    return result


def save(result, out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    (out / "ghost_results.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    with (out / "blind_occupancy.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["site_id", "species_id", "wave", "p_occupied", "p_low_90", "p_high_90", "occupied_pred", "detected_raw"])
        for c in result["cells"]:
            if c["set"] == "BLIND":
                for i, wave in enumerate(WAVES):
                    w.writerow([c["site"], c["species"], wave, c["there"][i], c["low"][i], c["high"][i], int(c["there"][i] >= 0.5),
                                "" if c["raw"][i] is None else c["raw"][i]])
    with (out / "trends.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["site_id", "set", "region", "species_id", "label", "p_real_loss", "loss_low_90", "loss_high_90",
                    "p_real_gain", "p_W0", "p_W3", "raw_W0", "raw_W3"])
        for c in result["cells"]:
            w.writerow([c["site"], c["set"], c["region"], c["species"], c["label"], c["loss"], *c["loss_range"], c["gain"],
                        c["there"][0], c["there"][3], c["raw"][0], c["raw"][3]])
    with (out / "field_plan.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["site_id", "region", "audit_cost", "value", "real_losses", "unsure"])
        for s in result["sites"]:
            if s["visit"]:
                w.writerow([s["site"], s["region"], s["cost"], s["value"], s["losses"], s["unsure"]])
        w.writerow([]); w.writerow(["total_cost", result["plan"]["used"], "budget", result["plan"]["budget"]])
    with (out / "regions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["region", "priority_rank", "priority", "real_losses", "ghosts", "false_gains", *[f"raw_richness_{x}" for x in WAVES], *[f"real_richness_{x}" for x in WAVES]])
        for r in sorted(result["regions"], key=lambda r: r["rank"]):
            w.writerow([r["region"], r["rank"], r["priority"], r["losses"], r["ghosts"], r["false_gains"], *r["raw"], *r["real"]])


_kept = {"at": None, "r": None}


def load():
    """The saved results. Read again only when the file changed."""
    p = OUT / "ghost_results.json"
    if not p.exists():
        return None
    at = p.stat().st_mtime_ns
    if _kept["at"] != at:
        _kept["r"], _kept["at"] = json.loads(p.read_text(encoding="utf-8")), at
    return _kept["r"]


def facts(question=""):
    """A short text about the results for the chat. Sites and animals named in the question get their details."""
    r = load()
    if not r:
        return ""
    c, pl = r["check"], r["plan"]
    lines = [
        "This is the bonus mission 'The Ghost Population': which animals are really disappearing, and which are only no longer detected. "
        f"Data: {r['data']['sites']} sites ({r['data']['cal']} CAL with answers, {r['data']['blind']} BLIND without), 10 animals (SP01-SP10), waves W0-W3, "
        f"{r['data']['surveys']} camera and sound surveys. {sum(v for k, v in r['data']['fixes'].items() if k != 'Rows read')} problems in the data were fixed.",
        f"Why raw detections mislead: share of detectors that were off W0..W3: {[w['off'] for w in r['waves']]}; working minutes {[w['minutes'] for w in r['waves']]}; "
        f"share on the new firmware F2: {[w['new_firmware'] for w in r['waves']]}. F2 gives more false alarms ({r['machines'].get('F2_absent')} against {r['machines'].get('F1_absent')} on F1). "
        f"Tree cover fell {[w['canopy'] for w in r['waves']]}, which causes real losses.",
        f"Test on CAL sites the model never saw: {c['ours']['accuracy']:.1%} right (raw detections {c['raw']['accuracy']:.1%}). Real losses found: "
        f"{c['losses']['ours']['precision']:.0%} of flagged are true (raw data {c['losses']['raw']['precision']:.0%}), {c['losses']['ours']['recall']:.0%} of true losses found.",
    ]
    for g in sorted(r["regions"], key=lambda g: g["rank"]):
        lines.append(f"Region {g['region']} (priority {g['rank']}): animals per site seen in raw data W0..W3 {g['raw']}, really there {g['real']}; "
                     f"real losses {g['losses']}, ghosts {g['ghosts']}, false increases {g['false_gains']}.")
    lines.append(f"Field visits chosen: {', '.join(pl['sites'])}; cost {pl['used']} of {pl['budget']} units, at least {pl['least']} per region.")
    for s in r["species"]:
        lines.append(f"{s['species']} ({s['guild'].replace('_', ' ')}, protection weight {s['weight']}): sites seen raw W0..W3 {s['raw']}, really there {s['real']}, "
                     f"real losses {s['losses']}, ghosts {s['ghosts']}, false increases {s['false_gains']}.")
    q = question.upper()
    names = {f"SITE-{int(n):03d}" for n in __import__("re").findall(r"SITE[-\s]?(\d{1,3})", q)}
    for c in r["cells"]:
        if c["site"] in names:
            lines.append(f"{c['site']} {c['species']} ({c['set']}, {c['region']}): {LABELS[c['label']]}; chance there W0..W3 {c['there']}; "
                         f"chance of real loss {c['loss']} (range {c['loss_range']}); raw detected W0..W3 {c['raw']}.")
    for s in r["sites"]:
        if s["site"] in names:
            lines.append(f"{s['site']}: visit {'yes' if s['visit'] else 'no'}, cost {s['cost']}, working minutes W0..W3 {s['minutes']}, tree cover {s['canopy']}.")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    run(rounds=int(sys.argv[1]) if len(sys.argv) > 1 else ROUNDS)
