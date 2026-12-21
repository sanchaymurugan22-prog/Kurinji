"""What happens to a finding after it is added, one step at a time.

Steps 1 and 2 are done here. Steps 3, 4 and 5 are done by the animal AI in ai/engine.py.
"""
import logging
import os
import queue
import threading

from . import db, media
from .config import FILES

log = logging.getLogger("kurinji")
_todo = queue.Queue()
OFF = os.environ.get("KURINJI_AI") == "0"     # used only by the tests of the screens
STEPS = ["clean", "picture", "name", "place", "similar"]


def engine():
    """The animal AI. It is opened on first use, because it needs a few seconds."""
    from ai import engine as ai
    return ai


def state():
    from ai.models import models
    return models.state["step"]


def add(finding_id):
    _todo.put(finding_id)


def _save(finding_id, steps, **more):
    with db.connect() as con:
        db.update(con, "findings", finding_id, steps=steps, **more)


def run(finding_id):
    with db.connect() as con:
        row = con.execute("SELECT * FROM findings WHERE id=?", (finding_id,)).fetchone()
    if not row:
        return
    f = db.unpack(row)
    steps = [{"key": k, "state": "todo", "note": ""} for k in STEPS]
    quality = f["quality"] or {}

    steps[0].update(state="now")
    _save(finding_id, steps)
    sound = photo = None
    if f["sound"]:
        sound = media.read_sound(FILES / f["sound"])
        quality["sound"] = media.sound_quality(sound)
    if f["photo"]:
        photo = media.read_photo(FILES / f["photo"])
        quality["photo"] = media.photo_quality(photo)
    steps[0].update(state="done", note="Files open correctly")

    steps[1].update(state="now")
    _save(finding_id, steps, quality=quality)
    spectro = f["spectro"]
    if sound is not None and not spectro:
        spectro = f"{f['sound_sha'][:24]}_sound.png"
        media.draw_sound(sound, FILES / spectro)
    notes = []
    if photo is not None:
        q = quality["photo"]
        notes.append("Photo is very dark" if q["dark"] else "Photo is blurred" if q["blurred"] else "Photo is clear enough")
    if sound is not None:
        notes.append("Sound is almost silent" if quality["sound"]["silent"] else "Sound picture is ready")
    steps[1].update(state="done", note=". ".join(notes))
    seconds = quality.get("sound", {}).get("seconds")

    _save(finding_id, steps, spectro=spectro, seconds=seconds, quality=quality)
    engine().analyse(finding_id, steps, lambda: _save(finding_id, steps), alone=_todo.qsize() == 0)


def learn():
    """A scientist answered: unknown findings that are like it are looked at again."""
    _todo.put("learn")


def _worker():
    many = 0
    while True:
        job = _todo.get()
        try:
            if job == "learn":
                engine().recheck(only_open=True)
            else:
                many += 1
                run(job)
        except media.BadFile as e:
            _save(job, [{"key": "clean", "state": "bad", "note": str(e)}])
        except Exception:
            log.exception("Finding %s could not be checked", job)
            if job != "learn":
                _save(job, [{"key": "clean", "state": "bad", "note": "Something went wrong while checking this file."}])
        if _todo.empty():                         # nothing is left to check
            try:
                with db.connect() as con:
                    labels = con.execute("SELECT COUNT(label) FROM findings WHERE sample=0").fetchone()[0]
                if labels:
                    if many > 1:                  # a whole dataset came in: use all its names for all its files
                        engine().recheck()
                    engine().score()
            except Exception:
                log.exception("The groups could not be updated")
            many = 0


def _repaint():
    """Draw the old sound pictures once more after their colours changed. The sounds and fingerprints stay the same."""
    with db.connect() as con:
        if db.setting(con, "sound_colours") == "forest":
            return
        rows = con.execute("SELECT sound, spectro FROM findings WHERE sound IS NOT NULL AND spectro IS NOT NULL").fetchall()
    for sound, picture in {(r["sound"], r["spectro"]) for r in rows}:
        try:
            new = FILES / f"{picture}.new"
            media.draw_sound(media.read_sound(FILES / sound), new)
            new.replace(FILES / picture)
        except Exception:
            log.exception("A sound picture could not be drawn again")
    with db.connect() as con:
        db.set_setting(con, "sound_colours", "forest")


def start():
    threading.Thread(target=_worker, daemon=True, name="kurinji-checker").start()
    threading.Thread(target=_repaint, daemon=True, name="kurinji-painter").start()
    with db.connect() as con:                     # finish anything left from last time
        left = con.execute("SELECT id FROM findings WHERE kind='waiting' AND sample=0 ORDER BY id").fetchall()
    for row in left:
        add(row["id"])
    if not OFF:
        from ai.models import warm
        warm()
