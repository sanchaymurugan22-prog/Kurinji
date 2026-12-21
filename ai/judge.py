"""How Kurinji decides. No files and no database here, only rules that a person can read and test.

Every answer is one of four: known, new (maybe unknown to us), unsure, noise.
A name is given only when the clues are strong enough. Otherwise Kurinji says so.
"""
from . import species

KNOWN_PHOTO, KNOWN_SOUND = .60, .50      # this sure, or more -> a name is given
MAYBE_PHOTO, MAYBE_SOUND = .35, .28      # between the two -> "not sure"
FAINT_CALL = .08                         # below this, it is only the pattern of rain, wind or a machine
CLEAR_CALL = .30                         # a call this clear, with no name -> maybe new
NILGIRIS = (11.0, 11.9, 76.1, 77.2)      # south, north, west, east
NOT_ANIMAL = ("homo sapiens", "motor", "engine", "siren", "music", "firework", "gun", "noise", "human", "speech", "tool", "chainsaw", "rain", "wind", "thunder",
              "vehicle", "aircraft", "environment", "silence", "bell", "alarm", "drum", "helicopter", "train", "boat", "water")


def r(icon, title, text, soft=0, **fill):
    out = {"icon": icon, "title": title, "text": text, "soft": soft}
    return {**out, "fill": fill} if fill else out


def pc(x):
    return f"{min(99, max(1, round(x * 100)))}%"


def nice(sci, name):
    """One name for one animal, whatever the model calls it."""
    a = species.find(sci) or species.find(name)
    if a:
        return a["name"], a["sci"]
    return (name[:1].upper() + name[1:]) if name else sci, sci


def in_south(lat, lon):
    """The southern Western Ghats and the land around them. Here Kurinji knows which wild mammals live."""
    return lat is not None and lon is not None and 8 <= lat <= 14.5 and 74 <= lon <= 79


def where(lat, lon):
    """Is this spot in India, and in the Nilgiris? None means that the place is not known."""
    if lat is None or lon is None:
        return None, None
    s, n, w, e = NILGIRIS
    return 6 <= lat <= 36 and 68 <= lon <= 98, s <= lat <= n and w <= lon <= e


# ---------------------------------------------------------------- photo
def crop_name(crop, india, south=False, lives=None):
    """The best name for one animal in the photo, after the place has been used.

    Example: African elephant 51%, Asian elephant 48%. Only one of them lives in India,
    so the score of the other one moves to it. This is allowed only when it was already a strong guess,
    or when it is the only animal of its group that lives here.
    """
    names, group = {}, (0, None)
    for n in crop["names"]:
        if len(n["sci"].split()) < 2 or n["sci"].split()[-1] in ("species", "sp."):
            if n["name"] not in ("blank", "animal", "bird", "human", "vehicle", "no cv result") and n["family"]:
                group = max(group, (n["p"], n["name"]), key=lambda x: x[0])
            continue                                           # only a group, like "macaque species", is not a name
        word, sci = ("Red junglefowl", "Gallus gallus murghi") if "red junglefowl" in n["name"] else nice(n["sci"], n["name"])       # wild, not the farm chicken
        e = names.setdefault(word, {**n, "name": word, "sci": sci, "from": n["sci"], "p": 0.0, "ps": 0.0})
        e["p"] += n["p"]                                       # two old names of one animal count together
    names = sorted(names.values(), key=lambda n: -n["p"])
    for n in names:
        known = species.find(n["sci"])
        if india is False or known:
            n["away"] = False
        elif south and n["group"] == "mammalia":
            n["away"] = not species.lives_here(n["sci"])
        elif south and n["name"] == "Red junglefowl":
            n["away"] = True                                   # in the south, the wild one is the grey junglefowl
        elif lives and n["group"] == "aves":
            n["away"] = n["outside"] or (n["sci"].lower() in lives[1] and n["sci"].lower() not in lives[0])
        else:
            n["away"] = bool(n["outside"])
    best = names[0] if names else None
    out = {"name": None, "p": 0, "moved": None, "away": None, "only": None, "group": group, "list": [], "raw": best and (best["name"], best["sci"], best["p"])}
    if not best:
        return out
    here = [n for n in names if not n["away"]]
    if here:
        top = here[0]
        family = crop["families"].get(top["family"], top["p"])
        near = sum(n["p"] for n in here if n["family"] == top["family"])
        far = [n for n in names if n["away"] and n["family"] == top["family"]]
        strong = top["p"] >= (.25 if india else .35) and top["p"] >= .3 * family
        out.update(name=top, p=min(.99, top["p"]))
        if strong and sum(n["p"] for n in far) > .02:
            out.update(p=min(.99, top["p"] + sum(n["p"] for n in far) * top["p"] / near), moved=far[0])
    if south and out["p"] < KNOWN_PHOTO:
        total = {}
        for n in names:
            one = species.only_one(n["from"])
            if one:
                total[one] = total.get(one, 0) + n["p"]
        one = max(total, key=total.get, default=None)
        if one and total[one] >= .68:
            a = species.find(one)
            look = next(n for n in names if species.only_one(n["from"]) == one)
            out.update(name={"name": one, "sci": a["sci"], "family": "", "p": total[one]}, p=min(.85, total[one] * .9), moved=None, only=look if look["name"] != one else None)
    if best["away"] and best["p"] >= .6 and out["p"] < KNOWN_PHOTO:
        out["away"] = best                                     # sure about the animal, but it does not live here
    if india is None and best["p"] >= .6 and out["p"] < best["p"]:
        out.update(name=best, p=min(.99, best["p"]), away=None, moved=None)
    seen = {}
    for n in ([out["name"]] if out["only"] else []) + (here or names):
        seen[n["name"]] = max(seen.get(n["name"], 0), out["p"] if n is out["name"] else n["p"])
    out["list"] = sorted(seen.items(), key=lambda x: -x[1])[:4]
    return out


def photo(seen, quality, india, learned=None, south=False, lives=None):
    """What the photo says by itself."""
    crops, boxes = seen["crops"], seen["boxes"]
    animals = [b for b in boxes if b["what"] == "animal"]
    poor = "dark" if quality.get("dark") else "blurred" if quality.get("blurred") else None
    one = [crop_name(c, india, south, lives) for c in crops]
    out = {"kind": "unsure", "name": None, "sci": None, "p": 0, "names": [], "why": [], "title": None, "poor": poor, "also": [], "learned": False,
           "type": {"aves": "bird", "mammalia": "mammal"}.get(crops[0]["names"][0]["group"]) if crops and crops[0]["names"] else None,
           "clear": animals[0]["sure"] if animals else 0, "count": len([b for b in animals if b["sure"] >= .3]),
           "raw": [c["raw"] for c in one if c["raw"]]}
    people = [c for c in crops if c["names"] and c["names"][0]["name"] == "human" and c["names"][0]["p"] >= .6]
    if poor and out["clear"] >= .8:
        poor = out["poor"] = None                              # the photo is dark, but the animal itself is easy to see
    if people and len(people) == len(crops) and not (learned and learned["p"] >= KNOWN_PHOTO):
        out.update(title="A person is in the way", why=[r("cam", "A person or a hand fills the photo", "A small animal may be there too, so a person should look")])
        return split(out)
    if seen["whole"]:                                          # the finder saw no animal
        best = one[0]
        if best["p"] >= .9 and not poor:
            out.update(kind="known", name=nice(best["name"]["sci"], best["name"]["name"]), p=best["p"], names=best["list"], count=1)
        elif any(b["what"] == "human" and b["sure"] > .4 for b in boxes):
            out.update(kind="noise", title="Only a person", why=[r("cam", "A person is in the photo", "No animal was found")])
        elif any(b["what"] == "vehicle" and b["sure"] > .4 for b in boxes):
            out.update(kind="noise", title="Only a vehicle", why=[r("cam", "A vehicle is in the photo", "No animal was found")])
        elif poor:
            out.update(title="Too dark to tell" if poor == "dark" else "Too blurred to tell", why=[poor_reason(poor)])
        else:
            out.update(kind="noise", title="Empty photo", why=[r("cam", "No animal in the photo", "Only plants, ground or sky were found")])
        return split(out)
    votes = {}                                                 # several animals in one photo vote together
    for c, b in zip(one, animals):
        if c["name"]:
            key = nice(c["name"]["sci"], c["name"]["name"])
            votes.setdefault(key, []).append((c["p"], b["sure"], c))
    ranked = sorted(votes.items(), key=lambda v: -(max(p for p, _, _ in v[1]) + .08 * (len(v[1]) - 1)))
    if learned and learned["p"] >= KNOWN_PHOTO and (not ranked or learned["p"] > max(p for p, _, _ in ranked[0][1])):
        out.update(kind="known", name=nice("", learned["name"]), p=learned["p"], names=[[learned["name"], learned["p"]]], learned=True,
                   why=[r("people", "Learned from people", "It looks like {n} photos that people named {a}" if learned["n"] > 1 else "It looks like a photo that people named {a}", n=learned["n"], a=learned["name"])])
        return split(out)
    if not ranked:
        ranked = [((None, None), [(0, 0, one[0])])]
    (name, sci), group = ranked[0]
    p, _, c = max(group, key=lambda g: g[0])
    out.update(p=p, names=[list(x) for x in c["list"]], also=[n[0] for n, g in ranked[1:] if max(x for x, _, _ in g) >= .7 and name and n[0] != name])
    small = crops[0]["pixels"] < 60
    foreign = [x for x in one if x["away"]]
    if p < KNOWN_PHOTO and len(foreign) * 2 >= len(one):        # most of the animals point to one that does not live here
        c = max(foreign, key=lambda x: x["away"]["p"])
    if c["moved"] and p >= MAYBE_PHOTO:
        gone = c["moved"]["name"]
        out["why"].append(r("pin", "{a} was ruled out", "It does not live in this area", a=gone))
    if c["only"] and p >= MAYBE_PHOTO:
        out["why"].append(r("pin", "It looks like {a}", "That animal does not live here. {b} is the only one of its group in the Nilgiris", a=c["only"]["name"], b=name))
    if p >= KNOWN_PHOTO:
        out.update(kind="known", name=(name, sci))
    elif c["away"]:
        a = c["away"]["name"]
        out.update(title="Does not fit this place", names=[[a, min(.99, c["away"]["p"])]], away=a,
                   why=[r("cam", "It looks like {a}", "The photo match is {p}", a=a, p=pc(c["away"]["p"])),
                        r("pin", "Place: does not fit", "{a} does not live in this area, so a person should look", a=a)])
    elif poor or small:
        out.update(title="Too dark to tell" if poor == "dark" else "Too blurred to tell" if poor else "Too far away to tell",
                   why=[poor_reason(poor or "small")])
    elif p >= MAYBE_PHOTO:
        out.update(title="Name not sure", why=out["why"] + [r("search", "Best guess: {a}, {p}", "Too low, so Kurinji does not give a name", a=name, p=pc(p))])
    elif crops[0]["names"] and not crops[0]["names"][0]["sci"] and crops[0]["names"][0]["p"] > .7 and crops[0]["names"][0]["group"] == "aves":
        out.update(title="A bird, name not sure", why=[r("cam", "It is a bird", "Its exact kind could not be told from this photo")])
    elif c["group"][0] >= .5:
        out.update(title="Name not sure", why=[r("cam", "Its group is known: {a}", "Its exact kind could not be told from this photo", a=c["group"][1][:1].upper() + c["group"][1][1:])])
    elif out["clear"] >= .5:
        out.update(kind="new", why=[r("check", "It is clearly an animal", "{p} sure that this is an animal", p=pc(out["clear"])),
                                    r("search", "It matches no known animal", "The closest match is only {p}, too low to use", p=pc(p))])
    else:
        out.update(title="Name not sure", why=[r("cam", "The animal is hard to see", "It may be hidden, or it may be a plant")])
    return split(out)


def poor_reason(poor):
    return {"dark": r("cam", "The photo is too dark", "Something may be there, but its shape is not clear"),
            "blurred": r("cam", "The photo is too blurred", "Something may be there, but its shape is not clear"),
            "small": r("cam", "The animal is too far away", "It is only a few dots wide in the photo")}[poor]


def split(out):
    if out["name"]:
        out["name"], out["sci"] = out["name"]
    return out


# ---------------------------------------------------------------- sound
def sound(heard, s, quality, lives, nilgiris, learned=None):
    """What the sound says by itself. 'lives' is BirdNET's list of animals for this place and week, or None.
    s["ear"] is how sure our own trained model is that this is an animal, or None if it is not trained yet."""
    ear = s.get("ear")
    own = [r("wave", "Our own model: {p} an animal", "We trained it to tell animals from rain, wind and machines", p=pc(ear))] if ear is not None else []
    score, raw = {}, []
    for h in heard:
        sci, _, common = h["name"].partition("_")
        other = any(w in sci.lower() for w in NOT_ANIMAL) and not species.find(sci) and (len(sci.split()) != 2 or sci.lower() == common.lower() or "human" in sci.lower() or sci.lower() == "homo sapiens")
        e = score.setdefault(sci, {"name": nice(sci, common or sci), "ps": [], "other": other})
        e["ps"].append(h["p"])
        if not other:
            raw.append((*e["name"], h["p"]))
    for sci, e in score.items():
        ps = sorted(e["ps"], reverse=True)
        again = 1.0
        for p in ps[:3]:
            again *= 1 - .5 * p                                # heard again and again counts a little more
        e["p"] = max(ps[0], 1 - again)
        e["fits"] = True
        if lives and not e["other"]:
            here, every = lives
            local = species.find(sci) if nilgiris else None
            e["fits"] = bool(local) or sci.lower() in here or sci.lower() not in every
        e["use"] = e["p"] if e["fits"] else e["p"] * .35
    most = max((sum(e["ps"]) for e in score.values()), default=1)
    # The main animal is the one that is both sure and heard for most of the time
    animals = sorted((e for e in score.values() if not e["other"]), key=lambda e: -(e["use"] + (.25 * sum(e["ps"]) / most if e["use"] >= KNOWN_SOUND else 0)))
    others = max((e["p"] for e in score.values() if e["other"]), default=0)
    best = animals[0] if animals else None
    out = {"kind": "noise", "name": None, "sci": None, "p": best["use"] if best else 0, "names": [[e["name"][0], round(e["use"], 3)] for e in animals[:4] if e["use"] >= .08],
           "why": [], "title": None, "also": [], "learned": False, "clear": s["clear"], "raw": sorted(raw, key=lambda x: -x[2])[:1] + [x for x in raw if x[2] >= .5], "fits": best["fits"] if best else None}
    strange = next((e for e in animals if not e["fits"] and e["p"] >= .75), None)
    if quality.get("silent") and not (best and best["use"] >= KNOWN_SOUND):
        out.update(title="Empty sound", why=[r("wave", "The sound is almost silent", "The recorder may have been covered or switched off")])
    elif best and best["use"] >= KNOWN_SOUND:
        out.update(kind="known", name=best["name"], also=[e["name"][0] for e in animals[1:4] if e["use"] >= KNOWN_SOUND])
    elif learned and learned["p"] >= KNOWN_PHOTO and s["calls"]:
        out.update(kind="known", name=nice("", learned["name"]), p=learned["p"], names=[[learned["name"], learned["p"]]], learned=True,
                   why=[r("people", "Learned from people", "It sounds like {n} calls that people named {a}" if learned["n"] > 1 else "It sounds like a call that people named {a}", n=learned["n"], a=learned["name"])])
    elif strange:
        a = strange["name"][0]
        out.update(kind="unsure", title="Does not fit this place", away=a, names=[[a, strange["p"]]],
                   why=[r("wave", "It sounds like {a}", "The sound match is {p}", a=a, p=pc(strange["p"])),
                        r("pin", "Place: does not fit", "{a} is not expected here at this time of year", a=a)])
    elif others >= .5 and others > out["p"]:
        out.update(title="Only people or machines", why=[r("wave", "This is not an animal", "It sounds like people, music or an engine")])
    elif best and best["use"] >= MAYBE_SOUND and s["calls"]:
        out.update(kind="unsure", title="Name not sure",
                   why=[r("search", "Best guess: {a}, {p}", "Too low, so Kurinji does not give a name", a=best["name"][0], p=pc(best["use"]))])
    elif ear is not None and ear < .25 and s["clear"] < .9:
        out.update(title="Not an animal sound", why=own + [r("search", "No animal name fits", "It was compared with 11,700 animals")])
    elif (s["clear"] >= CLEAR_CALL and (ear is None or ear >= .5)) or (ear is not None and ear >= .85 and s["clear"] >= .12):
        why = own + [r("check", "It is a clear animal call", "It stands out from the rain and wind"),
               r("search", "It matches no known animal", "The closest match is only {p}, too low to use", p=pc(out["p"])) if best else
               r("search", "It matches no known animal", "It was compared with 11,700 animals")]
        if s["calls"] >= 3:
            why.append(r("clock", "It comes again and again", "{n} calls in {s} seconds", n=s["calls"], s=round(s["seconds"])))
        out.update(kind="new", why=why)
    elif s["clear"] >= FAINT_CALL:
        out.update(kind="unsure", title="Too faint to tell", why=own + [r("wave", "Something is calling far away", "The call is too weak to name")])
    elif s.get("steady", 0) > 6.5:
        out.update(kind="unsure", title="One steady tone", why=[r("wave", "One tone that does not stop", "It can be insects singing together, or a machine")])
    elif ear is not None and ear >= .85:
        out.update(kind="unsure", title="Too faint to tell", why=own + [r("search", "No clear call was found", "A person can listen to make sure")])
    else:
        wind = s["low"] > .6
        out.update(title="Only wind" if wind else "Only rain or wind",
                   why=own + [r("wave", "The sound never stops", "Animal calls have short gaps between them"),
                        r("search", "No call pattern found", "It fills every pitch, as rain and wind do")])
    return split(out)


# ---------------------------------------------------------------- all clues together
def together(ph, so, f, nilgiris, india, here=None):
    """Joins photo, sound, place and time into one answer with its reasons."""
    why, about = [], None
    parts = [x for x in (ph, so) if x]
    known = [x for x in parts if x["kind"] == "known"]
    lead, kind, sure = None, None, None
    if ph and so:
        scores = {}
        for x in parts:
            for n, p in x["names"]:
                scores.setdefault(n, []).append(p)
        both = max(((1 - (1 - v[0]) * (1 - v[1]), n) for n, v in scores.items() if len(v) == 2 and min(v) >= .2), default=None)
        if both and both[0] >= .6 and (not known or both[1] in [k["name"] for k in known]):
            kind, sure = "known", both[0]
            lead = {"name": nice("", both[1])}
            lead = {**split(dict(lead)), "kind": "known"}
            why.append(r("check", "Photo and sound agree", "Both point to {a}", a=both[1]))
        elif len(known) == 2:
            kinds = [(species.find(k["name"]) or {}).get("kind") or k.get("type") for k in known]
            same_type = kinds[0] == kinds[1] or (kinds[0] == "bird" and kinds[1] is None)
            strong = max(known, key=lambda k: k["p"])
            weak = known[0] if strong is known[1] else known[1]
            if same_type and strong["p"] - weak["p"] < .15:
                kind, lead = "unsure", {"name": None, "sci": None, "title": "Clues do not agree"}
                why.append(r("q", "Photo and sound do not agree", "The photo says {a}, the sound says {b}", a=ph["name"], b=so["name"]))
            else:
                kind, lead = "known", strong if same_type else ph
                sure = lead["p"] - (.1 if same_type else 0)
                if same_type:
                    why.append(r("q", "The other clue says {a}", "It was weaker, so it lowered how sure the answer is", a=weak["name"]))
                else:
                    why.append(r("wave", "Another animal was heard: {a}", "Two different animals can be in one place", a=so["name"]))
    if kind is None:
        order = {"known": 0, "new": 1, "unsure": 2, "noise": 3}
        lead = min(parts, key=lambda x: (order[x["kind"]], -x["clear"]))
        kind, sure = lead["kind"], lead["p"]
    name = lead["name"] if kind == "known" else None
    a = species.find(name) if name else None

    # reasons, one for each clue
    facts = []
    for x, icon, word in ((ph, "cam", "Photo"), (so, "wave", "Sound")):
        if x is None and f[word.lower()]:
            facts.append(r(icon, f"{word}: not checked", "This part of the AI is not running", 1))
        elif x is None:
            facts.append(r(icon, f"{word}: not given", "Left out, so it did not change the answer", 1))
        elif kind == "known":
            match = dict((n, p) for n, p in x["names"]).get(name)
            if match and not x["learned"]:
                n = x.get("count", 0)
                facts.append(r(icon, word + ": {p} match", "{n} animals found" if n > 1 else "One animal found" if icon == "cam" else "Its call was heard", p=pc(match), n=n))
            elif x["kind"] in ("noise", "unsure", "new"):
                facts.append(r(icon, f"{word}: no name from it", "It was too unclear to help", 1))
            facts += x["why"] if x["kind"] == "known" else []
        else:
            facts += x["why"] if x is lead or x["kind"] == kind else []
    why = facts[:1] + why + facts[1:] if why else facts
    also = sorted({n for x in parts for n in x["also"]} - {name})
    if also:
        why.append(r("group", "More than one animal", "Also found: {a}", a=also[0]) if len(also) == 1 else
                   r("group", "More than one animal", "Also found: {a}, {b}", a=also[0], b=also[1]))

    if kind == "known":
        # place
        if india is None:
            why.append(r("pin", "Place: not given", "Left out, so it did not change the answer", 1))
        elif (nilgiris and a) or (here and lead.get("sci", "").lower() in here[0]):
            why.append(r("pin", "Place: fits", "{a} lives in this area", a=name))
            sure = min(.99, sure + .02)
        elif here and lead.get("sci", "").lower() in here[1]:
            why.append(r("pin", "Place: unusual", "{a} is not expected here, so a person should look", a=name))
            sure *= .85
        else:
            why.append(r("pin", "Place: possible", "{a} can live in India", a=name) if india else r("pin", "Place: not checked", "There is no animal list for this place", 1))
        # time
        hour = int(f["taken_at"][11:13]) if f["taken_at"] and "T" in f["taken_at"] else None
        if hour is None:
            why.append(r("clock", "Time: not given", "Left out, so it did not change the answer", 1))
        elif a and a["active"] != "any":
            dark = hour < 5 or hour >= 19
            if (a["active"] == "night") == dark or hour in (5, 6, 18, 19):
                why.append(r("clock", "Time: fits", "This animal is active at this hour"))
            else:
                why.append(r("clock", "Time: unusual", "This animal is mostly active in the day" if dark else "This animal is mostly active at night"))
                sure *= .93
        sure = round(max(.5, min(.99, sure)), 3)
    names = []
    for x in sorted(parts, key=lambda x: x is not lead):
        for n, p in x["names"]:
            if p >= .02 and n not in [m[0] for m in names]:
                names.append([n, round(p, 3)])
    if name:
        names = [[name, max(sure, dict((n, p) for n, p in names).get(name, 0))]] + [n for n in names if n[0] != name]
    closest = max((p for _, p in names), default=0)
    out = {"kind": kind, "sure": sure if kind == "known" else None, "title": name or lead.get("title"), "sci": lead.get("sci") if kind == "known" else None,
           "names": [] if kind == "noise" else names[:4], "reasons": why[:7], "about": about, "also": also, "away": next((x["away"] for x in parts if x.get("away") and kind == "unsure"), None),
           "clear": round(lead.get("clear", 0) or 0, 3), "closest": round(closest, 3), "from": "photo" if lead is ph or (ph and not so) else "sound"}
    return out
