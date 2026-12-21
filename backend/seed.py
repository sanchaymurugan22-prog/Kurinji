"""First start: makes the three logins and adds clearly marked sample findings."""
import json
import os
import shutil
from datetime import datetime, timedelta

from . import db, media, proof
from .config import DATA, FILES, PLACES, SOLUTION, demo_logins
from .security import check_password, hash_password, new_password

LOGIN_FILE = DATA / "demo_login.json"
SAMPLES = SOLUTION / "samples"


def r(icon, title, text, soft=0):
    return {"icon": icon, "title": title, "text": text, "soft": soft}


def p(clear, often, unusual):
    return {"clear": clear, "often": often, "unusual": unusual}


# title, kind, sure, place, habitat, hour, photo, sound, extra
ROWS = [
    ("Asian elephant", "known", .91, "Mudumalai", "Stream", "05:40", "elephant.jpg", None, dict(
        sci="Elephas maximus", spot=[150, 70],
        names=[["Asian elephant", .88], ["African elephant", .07]],
        about="African elephant was rejected. It does not live in India.",
        boxes=[[31, 23, 17, 59], [47.5, 15, 23, 69]],
        reasons=[r("cam", "Photo: 88% match", "Two animals found, both Asian elephant"),
                 r("pin", "Place: fits", "Asian elephants live in Mudumalai"),
                 r("clock", "Time: fits", "Early morning, beside water"),
                 r("wave", "Sound: not given", "Left out, so it did not change the answer", 1)])),
    ("Gaur", "known", .97, "Masinagudi", "Grassland", "05:25", "gaur.jpg", None, dict(
        sci="Bos gaurus", spot=[205, 95], names=[["Gaur", .97]],
        reasons=[r("cam", "Photo: 97% match", "One animal found"), r("pin", "Place: fits", "Gaur live in Masinagudi"),
                 r("wave", "Sound: not given", "Left out, so it did not change the answer", 1)])),
    ("Leopard", "known", .99, "Mudumalai", "Grassland", "04:10", "leopard.jpg", None, dict(
        sci="Panthera pardus", rare=1, spot=[120, 120], names=[["Leopard", .99]],
        reasons=[r("cam", "Photo: 99% match", "One animal found"), r("pin", "Place: fits", "Leopards live in Mudumalai"),
                 r("wave", "Sound: not given", "Left out, so it did not change the answer", 1)])),
    ("Spotted deer", "known", .75, "Mudumalai", "Shola forest", "06:05", "chital.jpg", None, dict(
        sci="Axis axis", spot=[230, 60], names=[["Spotted deer", .75], ["Another deer", .23]],
        reasons=[r("cam", "Photo: 75% match", "A group of deer found"), r("pin", "Place: fits", "Spotted deer live in Mudumalai"),
                 r("wave", "Sound: not given", "Left out, so it did not change the answer", 1)])),
    ("Malabar whistling thrush", "known", .86, "Coonoor", "Stream", "03:50", None, "thrush.wav", dict(
        sci="Myophonus horsfieldii", spot=[395, 250], names=[["Malabar whistling thrush", .86]],
        reasons=[r("wave", "Sound: 86% match", "A long whistled song"), r("pin", "Place: fits", "This bird lives near Coonoor"),
                 r("cam", "Photo: not given", "Left out, so it did not change the answer", 1)])),
    ("Unknown 1", "new", None, "Avalanche", "Stream", "02:14", None, "unknown1.wav", dict(
        group_name="Unknown 1", about="Short, fast, like a frog", heard=12, rare=1, spot=[330, 150],
        priority=p(.88, .8, .94),
        reasons=[r("check", "It is a clear animal call", "The rain was separated from it"),
                 r("search", "It matches no known animal", "The closest match is only 21%, too low to use"),
                 r("clock", "It repeats in a pattern", "12 calls in 10 seconds")])),
    ("Unknown 2", "new", None, "Kotagiri", "Shola forest", "00:40", None, "unknown2.wav", dict(
        group_name="Unknown 2", about="One long falling whistle", heard=5, rare=1, spot=[255, 285],
        priority=p(.8, .45, .82),
        reasons=[r("check", "It is a clear animal call", "The rain was separated from it"),
                 r("search", "It matches no known animal", "The closest match is only 18%, too low to use"),
                 r("clock", "It repeats in a pattern", "5 calls in 10 seconds")])),
    ("Unknown 3", "new", None, "Coonoor", "Stream", "16:20", "macaque.jpg", None, dict(
        group_name="Unknown 3", about="Black animal, pale mane", heard=1, rare=1, spot=[505, 190],
        priority=p(.7, .2, .74),
        reasons=[r("check", "It is clearly an animal", "97% sure that this is an animal"),
                 r("search", "The AI could not name it", "No animal name was strong enough to use"),
                 r("cam", "Seen from behind", "The face is hidden, so it needs a person")])),
    ("Too dark to tell", "unsure", .34, "Mukurthi", "Shola forest", "01:20", "dark.jpg", None, dict(
        reasons=[r("cam", "The photo is too dark", "Something is there, but its shape is not clear"),
                 r("search", "Best guess: a deer, 34%", "Too low, so Kurinji does not give a name"),
                 r("wave", "No sound was added", "A sound from the same place could help", 1)])),
    ("Only rain", "noise", None, "Avalanche", "Stream", "01:05", None, "rain.wav", dict(
        reasons=[r("wave", "The sound never stops", "Animal calls have short gaps between them"),
                 r("search", "No call pattern found", "It was compared with known animals and unknown groups")])),
]


def people(con):
    """Three logins. The password is made on this computer, so it is never in the code or on GitHub."""
    if con.execute("SELECT 1 FROM users").fetchone():
        return
    words = {}
    for uid, name, role, area in [("officer01", "Officer 01", "officer", "Mudumalai"),
                                  ("scientist01", "Scientist 01", "scientist", "All areas"),
                                  ("admin01", "Sanchay Murugan", "admin", "All areas")]:
        words[uid] = new_password()
        db.insert(con, "users", uid=uid, name=name, role=role, area=area, pw=hash_password(words[uid]))
    LOGIN_FILE.write_text(json.dumps(words, indent=1), encoding="utf-8")
    if os.name != "nt":
        LOGIN_FILE.chmod(0o600)


def samples(con):
    steps = [{"key": k, "state": "done", "note": ""} for k in ("clean", "picture", "name", "place", "similar")]
    day = datetime.now() - timedelta(days=1)
    for title, kind, sure, place, habitat, hour, photo, sound, extra in ROWS:
        h, m = hour.split(":")
        values = dict(title=title, kind=kind, sure=sure, place=place, habitat=habitat, sample=1, steps=steps,
                      taken_at=day.replace(hour=int(h), minute=int(m), second=0, microsecond=0).isoformat(timespec="minutes"),
                      lat=PLACES[place][0], lon=PLACES[place][1], created=db.now(), source="sample", **extra)
        if photo:
            shutil.copyfile(SAMPLES / photo, FILES / f"sample_{photo}")
            values.update(photo=f"sample_{photo}", photo_sha=media.sha(SAMPLES / photo))
        if sound:
            name = f"sample_{sound}"
            shutil.copyfile(SAMPLES / sound, FILES / name)
            x = media.read_sound(FILES / name)
            media.draw_sound(x, FILES / f"{name}.png")
            values.update(sound=name, sound_sha=media.sha(FILES / name), spectro=f"{name}.png", seconds=round(len(x) / media.RATE, 1))
        fid = db.insert(con, "findings", **values)
        seal(con, fid)
    first = con.execute("SELECT id FROM findings WHERE title='Unknown 1' AND sample=1").fetchone()["id"]
    db.alert(con, "spark", "Unknown 1 needs a scientist", "A clear call near Avalanche with no name", f"finding/{first}", sample=1)


def seal(con, fid):
    f = db.unpack(con.execute("SELECT * FROM findings WHERE id=?", (fid,)).fetchone())
    a, b = proof.make(f)
    db.update(con, "findings", fid, fp256=a, fp3=b)


def clear_samples(con):
    for row in con.execute("SELECT photo, sound, spectro FROM findings WHERE sample=1").fetchall():
        for name in row:
            if name:
                (FILES / name).unlink(missing_ok=True)
    con.execute("DELETE FROM findings WHERE sample=1")
    con.execute("DELETE FROM alerts WHERE sample=1")


def demo_people(con):
    """The public demo logins for the judges: made, or set back to the demo password, at every start.
    With demo mode off they are switched off, so nobody can use them any more."""
    from .config import DEMO_FILE
    logins = demo_logins()
    for d in logins:
        row = con.execute("SELECT * FROM users WHERE uid=?", (d["uid"],)).fetchone()
        if not row:
            db.insert(con, "users", uid=d["uid"], name=d["name"], role=d["role"], area=d["area"], pw=hash_password(d["password"]))
        elif not check_password(d["password"], row["pw"]) or row["role"] != d["role"] or not row["active"]:
            db.update(con, "users", row["id"], role=d["role"], active=1, pw=hash_password(d["password"]))
    if not logins and DEMO_FILE.exists():
        for d in json.loads(DEMO_FILE.read_text(encoding="utf-8")).get("logins", []):
            con.execute("UPDATE users SET active=0 WHERE uid=?", (d["uid"],))
            con.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE uid=?)", (d["uid"],))


def start():
    with db.connect() as con:
        people(con)
        demo_people(con)
        if db.setting(con, "samples") is None:
            samples(con)
            db.set_setting(con, "samples", True)
