"""Kurinji server. Start it with start.bat, then open http://localhost:8000"""
import json
import logging
import mimetypes
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ai import chat, library, voice, writer
from ai.species import WORDS

from . import bonus, chain, cloud, dataset, db, media, pipeline, proof, security, seed
from .area import area
from .config import WRITER, DATA, DEMO, FILES, FRONTEND, HABITATS, MAP_BOX, MAX_FILE, PLACES, demo_logins, demo_uids
from .security import me, need

# Some Windows computers have the wrong type saved for these files, and then the page stays blank.
for _end, _type in {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2",
                    ".json": "application/json"}.items():
    mimetypes.add_type(_type, _end)

admin, scientist = need("admin"), need("scientist", "admin")


@asynccontextmanager
async def life(app):
    db.start()
    seed.start()
    pipeline.start()
    if not pipeline.OFF:
        library.warm()
        chain.start()
        bonus.start()
    station = None if pipeline.OFF else cloud.start(app, {
        "show": show, "findings": findings, "map": on_map, "groups": groups, "alerts": alerts, "people": people, "data": data, "me": my_page, "ghost": ghost_view})
    yield
    if station:
        station.stop()

app = FastAPI(title="Kurinji", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Other websites must not be able to send orders using a logged-in person's browser."""
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "This request came from another website."}, 403)
    reply = await call_next(request)
    reply.headers["X-Content-Type-Options"] = "nosniff"
    reply.headers["Referrer-Policy"] = "same-origin"
    reply.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; "
                                                "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
    # "no-cache" makes the browser ask if a picture or page is newer, so a new design always shows at once
    if not request.url.path.startswith("/api/"):
        reply.headers["Cache-Control"] = "no-cache"
    elif "Cache-Control" not in reply.headers or not request.url.path.endswith(("/photo", "/sound", "/spectro")):
        reply.headers["Cache-Control"] = "no-store"
    return reply


# ---------------------------------------------------------------- login
class Login(BaseModel):
    uid: str = Field(max_length=60)
    password: str = Field(max_length=200)


@app.get("/api/demo")
def demo():
    """In demo mode the login screen is filled in. Passwords the admin has changed are not shown."""
    words = {}
    if DEMO and seed.LOGIN_FILE.exists():
        words = json.loads(seed.LOGIN_FILE.read_text(encoding="utf-8"))
    return {"logins": words, "demo": demo_logins()}


def no_demo(user):
    """The public demo logins can look at everything and use every feature, but not change people or delete data."""
    if user["uid"] in demo_uids():
        raise HTTPException(403, "This is a demo login. It can see everything, but it cannot change people or delete data.")


@app.post("/api/login")
def login(body: Login, response: Response, request: Request):
    token = security.login(body.uid.strip().lower(), body.password)
    response.set_cookie("kurinji", token, max_age=security.DAYS * 86400, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response, kurinji: str | None = Cookie(None)):
    if kurinji:
        security.logout(kurinji)
    response.delete_cookie("kurinji")
    return {"ok": True}


def person(u):
    return {"id": u["id"], "uid": u["uid"], "name": u["name"], "role": u["role"], "area": u["area"],
            "active": bool(u["active"]), "last_seen": u["last_seen"]}


@app.get("/api/me")
def my_page(user=Depends(me)):
    with db.connect() as con:
        work = con.execute("SELECT kind, COUNT(*) n FROM findings WHERE added_by=? GROUP BY kind", (user["id"],)).fetchall()
        checked = [json.loads(r["review"]) for r in con.execute("SELECT review FROM findings WHERE review IS NOT NULL")]
        mine = sorted(c["at"] for c in checked if c["by"] == user["uid"])
        return {**person(user), "prefs": json.loads(user["prefs"]), "added": {r["kind"]: r["n"] for r in work},
                "checked": len(mine), "last_check": mine[-1] if mine else None, "ai": pipeline.state(),
                "hide_places": db.setting(con, "hide_places", True), "places": PLACES, "habitats": HABITATS, "animals": WORDS}


class Prefs(BaseModel):
    lang: str | None = Field(None, pattern="^(en|ta|hi)$")
    read: bool | None = None
    big: bool | None = None
    alerts: bool | None = None


@app.patch("/api/me")
def save_prefs(body: Prefs, user=Depends(me)):
    prefs = {**json.loads(user["prefs"]), **body.model_dump(exclude_none=True)}
    with db.connect() as con:
        db.update(con, "users", user["id"], prefs=prefs)
    return prefs


# ---------------------------------------------------------------- findings
def show(row, user, con, full=False):
    """What this person may see. Officers do not get the exact spot of rare animals."""
    f = db.unpack(row)
    hidden = bool(f["rare"]) and user["role"] == "officer" and db.setting(con, "hide_places", True)
    keep = ("id", "title", "sci", "kind", "sure", "place", "taken_at", "habitat", "group_name", "about", "heard", "seconds",
            "priority", "sample", "sent", "review", "source", "created")
    out = {k: f[k] for k in keep} | {"place": area(f)}
    out.update(photo=bool(f["photo"]), sound=bool(f["sound"]), spectro=bool(f["spectro"]), hidden=hidden,
               lat=None if hidden else f["lat"], lon=None if hidden else f["lon"])
    if full:
        out.update({k: f[k] for k in ("note", "reasons", "names", "boxes", "steps", "quality", "tx")})
    return out


def one(con, finding_id):
    row = con.execute("SELECT * FROM findings WHERE id=?", (finding_id,)).fetchone()
    if not row:
        raise HTTPException(404, "This finding was not found.")
    return row


@app.get("/api/findings")
def findings(user=Depends(me)):
    with db.connect() as con:
        rows = con.execute("SELECT * FROM findings ORDER BY COALESCE(taken_at, created) DESC, id DESC LIMIT 3000").fetchall()
        return [show(r, user, con) for r in rows]


@app.get("/api/findings/{finding_id}")
def finding(finding_id: int, user=Depends(me)):
    with db.connect() as con:
        return show(one(con, finding_id), user, con, full=True)


@app.get("/api/findings/{finding_id}/{part}")
def file(finding_id: int, part: str, user=Depends(me)):
    if part not in ("photo", "sound", "spectro"):
        raise HTTPException(404, "Not found.")
    with db.connect() as con:
        name = one(con, finding_id)[part]
    path = FILES / name if name else None
    if not path or not path.exists():
        raise HTTPException(404, "This file was not found.")
    if part == "photo" and user["role"] == "officer" and path.suffix.lower() in (".jpg", ".jpeg"):
        return Response(media.without_place(path), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
    kinds = {**media.PHOTO, **media.SOUND}
    return FileResponse(path, media_type=kinds.get(path.suffix.lower(), "application/octet-stream"),
                        headers={"Cache-Control": "private, max-age=3600"})


def keep_file(upload, allowed, wrong):
    """Saves an upload under its own fingerprint, after checking that it really opens."""
    end = Path(upload.filename or "").suffix.lower()
    if end not in allowed:
        raise HTTPException(415, wrong)
    part = FILES / f"part_{secrets.token_hex(8)}{end}"
    size = 0
    try:
        with open(part, "wb") as f:
            while chunk := upload.file.read(1 << 20):
                size += len(chunk)
                if size > MAX_FILE:
                    raise HTTPException(413, "This file is bigger than 60 MB.")
                f.write(chunk)
        media.read_photo(part) if allowed is media.PHOTO else media.read_sound(part)
        code = media.sha(part)
        part.replace(FILES / f"{code[:24]}{end}")
        return f"{code[:24]}{end}", code
    except media.BadFile as e:
        raise HTTPException(422, str(e)) from e
    finally:
        part.unlink(missing_ok=True)


@app.post("/api/findings")
def add_finding(photo: UploadFile | None = File(None), sound: UploadFile | None = File(None),
                place: str = Form("", max_length=80), taken_at: str = Form("", max_length=30),
                habitat: str = Form("", max_length=40), note: str = Form("", max_length=500),
                lat: float | None = Form(None), lon: float | None = Form(None), user=Depends(me)):
    if not photo and not sound:
        raise HTTPException(422, "Add a sound or a photo first.")
    values = {}
    if photo:
        values["photo"], values["photo_sha"] = keep_file(photo, media.PHOTO, "Use a JPG, PNG or WebP photo.")
    if sound:
        values["sound"], values["sound_sha"] = keep_file(sound, media.SOUND, "Use a WAV, MP3, OGG, FLAC or M4A sound.")
    place = place.strip()
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        lat, lon = PLACES.get(place, (None, None))
    with db.connect() as con:
        tests = [f"{k}=?" for k in values if k.endswith("_sha")]
        same = con.execute(f"SELECT id, title FROM findings WHERE {' AND '.join(tests)}",
                           [v for k, v in values.items() if k.endswith("_sha")]).fetchone()
        if same:
            db.insert(con, "cleaned", what="copy", detail=same["title"], created=db.now())
            return {"id": same["id"], "copy": True}
        fid = db.insert(con, "findings", title="New finding", place=place or None, lat=lat, lon=lon,
                        taken_at=dataset.one_time(taken_at), habitat=habitat or None, note=note.strip() or None,
                        added_by=user["id"], created=db.now(), **values)
        seed.seal(con, fid)
    pipeline.add(fid)
    return {"id": fid, "copy": False}


@app.delete("/api/findings/{finding_id}")
def delete_finding(finding_id: int, user=Depends(admin)):
    no_demo(user)
    with db.connect() as con:
        row = one(con, finding_id)
        con.execute("DELETE FROM findings WHERE id=?", (finding_id,))
        con.execute("DELETE FROM seen WHERE finding_id=?", (finding_id,))
        for key in ("photo", "sound", "spectro"):
            if row[key] and not con.execute(f"SELECT 1 FROM findings WHERE {key}=?", (row[key],)).fetchone():
                (FILES / row[key]).unlink(missing_ok=True)
    return {"ok": True}


@app.post("/api/findings/{finding_id}/send")
def send(finding_id: int, user=Depends(me)):
    with db.connect() as con:
        f = one(con, finding_id)
        if not f["sent"]:
            db.update(con, "findings", finding_id, sent=1)
            db.alert(con, "flag", f"{f['title']} needs a scientist", f"Sent by {user['name']}", f"review/{finding_id}")
    return {"ok": True}


class Review(BaseModel):
    answer: str = Field(pattern="^(keep|name|noise)$")
    name: str = Field("", max_length=80)


@app.post("/api/findings/{finding_id}/review")
def review(finding_id: int, body: Review, user=Depends(scientist)):
    with db.connect() as con:
        f = db.unpack(one(con, finding_id))
        before = (f["review"] or {}).get("before") or {"title": f["title"], "kind": f["kind"]}
        change = {"keep": dict(title=before["title"], kind="new"), "noise": dict(title=before["title"], kind="noise")}.get(body.answer)
        if body.answer == "name":
            name, _ = dataset.one_name(body.name)
            if not name:
                raise HTTPException(422, "Type the animal name first.")
            change = dict(title=name, kind="known")
        change["told"] = None                            # the old explanation no longer fits
        change["review"] = {"answer": body.answer, "by": user["uid"], "name": user["name"], "at": db.now(), "before": before}
        db.update(con, "findings", finding_id, **change)
        words = {"keep": f"{before['title']} is kept as unknown", "name": f"{before['title']} is now {change['title']}",
                 "noise": f"{before['title']} is only noise"}[body.answer]
        db.alert(con, "flag", "A scientist answered", words, f"finding/{finding_id}")
        out = show(one(con, finding_id), user, con, full=True)
    pipeline.learn()
    return out


@app.delete("/api/findings/{finding_id}/review")
def undo_review(finding_id: int, user=Depends(scientist)):
    with db.connect() as con:
        f = db.unpack(one(con, finding_id))
        if f["review"]:
            db.update(con, "findings", finding_id, **f["review"]["before"])
            con.execute("UPDATE findings SET review=NULL, told=NULL WHERE id=?", (finding_id,))
        out = show(one(con, finding_id), user, con, full=True)
    pipeline.learn()
    return out


# ---------------------------------------------------------------- explore
@app.get("/api/map")
def on_map(user=Depends(me)):
    """Pins and trends. Counted from the findings, nothing is typed in by hand."""
    w, s, e, n = MAP_BOX
    pins, habitats, hours = [], {}, [0] * 24
    with db.connect() as con:
        for row in con.execute("SELECT * FROM findings WHERE kind IN ('known','new','unsure')"):
            f = show(row, user, con)
            if f["kind"] in ("known", "new"):
                if f["habitat"]:
                    habitats[f["habitat"]] = habitats.get(f["habitat"], 0) + 1
                if f["taken_at"] and "T" in f["taken_at"]:
                    hours[datetime.fromisoformat(f["taken_at"]).hour] += 1
            lat, lon = (row["lat"], row["lon"])
            if f["hidden"] and lat is not None:
                lat, lon = round(lat, 1), round(lon, 1)          # only the rough area
            if lat is not None and w <= lon <= e and s <= lat <= n:
                pins.append({"id": f["id"], "title": f["title"], "kind": f["kind"], "hidden": f["hidden"],
                             "x": round((lon - w) / (e - w) * 100, 2), "y": round((n - lat) / (n - s) * 100, 2)})
    towns = [{"name": k, "x": (lo - w) / (e - w) * 100, "y": (n - la) / (n - s) * 100} for k, (la, lo) in PLACES.items()]
    return {"pins": pins, "towns": towns, "hours": hours, "habitats": sorted(habitats.items(), key=lambda h: -h[1])}


@app.get("/api/groups")
def groups(user=Depends(me)):
    with db.connect() as con:
        dots = [{"x": json.loads(r["spot"])[0], "y": json.loads(r["spot"])[1], "kind": r["kind"], "title": r["title"], "id": r["id"]}
                for r in con.execute("SELECT id, title, kind, spot FROM findings WHERE spot IS NOT NULL")]
        rows = [show(r, user, con) for r in con.execute("SELECT * FROM findings WHERE group_name IS NOT NULL AND kind='new' ORDER BY id")]
    out = {}
    for f in rows:
        g = out.setdefault(f["group_name"], {"name": f["group_name"], "about": f["about"], "items": []})
        g["items"].append(f)
    return {"dots": dots, "groups": list(out.values())}


@app.get("/api/alerts")
def alerts(user=Depends(me)):
    with db.connect() as con:
        rows = con.execute("SELECT * FROM alerts WHERE admin_only=0 OR ?='admin' ORDER BY id DESC LIMIT 60", (user["role"],))
        return [dict(r) for r in rows]


@app.get("/api/proof/{finding_id}")
def proof_of(finding_id: int, user=Depends(me)):
    with db.connect() as con:
        f = db.unpack(one(con, finding_id))
    return {"id": f["id"], "title": f["title"], "same": proof.check(f), "sha256": f["fp256"], "sha3": f["fp3"],
            "created": f["created"], "tx": f["tx"], "locked_at": f["locked_at"]}


def polygon(work):
    """Runs something on Polygon, and turns every problem into a clear sentence."""
    try:
        return work()
    except chain.NoChain as e:
        raise HTTPException(503, str(e)) from e
    except Exception as e:
        logging.getLogger("kurinji").warning("Polygon: %s", type(e).__name__)
        raise HTTPException(503, "Polygon did not answer. Try again in a minute.") from e


@app.get("/api/proof/{finding_id}/chain")
def proof_on_chain(finding_id: int, user=Depends(me)):
    with db.connect() as con:
        f = db.unpack(one(con, finding_id))
    return {"record": polygon(lambda: chain.check(f))}


@app.post("/api/proof/{finding_id}/lock")
def lock_proof(finding_id: int, user=Depends(scientist)):
    with db.connect() as con:
        one(con, finding_id)
    return {"locked": polygon(lambda: chain.lock(finding_id))}


# ---------- the Ghost Population (bonus mission)
@app.get("/api/ghost")
def ghost_view(user=Depends(me)):
    return bonus.view(user["role"])


@app.post("/api/ghost/run")
def ghost_run(user=Depends(scientist)):
    if not bonus.run():
        raise HTTPException(409, "The results are already being made. Wait a few minutes.")
    return bonus.view(user["role"])


@app.post("/api/ghost/lock")
def ghost_lock(user=Depends(scientist)):
    return polygon(bonus.lock)


@app.get("/api/ghost/chain")
def ghost_chain(user=Depends(me)):
    return {"record": polygon(bonus.check)}


LANGS = "^(en|ta|hi)$"


class Said(BaseModel):
    me: bool = False
    text: str = Field("", max_length=4000)


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    lang: str = Field("en", pattern=LANGS)
    before: list[Said] = Field([], max_length=12)
    finding: int | None = None


@app.post("/api/ask")
def ask(body: Ask, user=Depends(me)):
    """The chat. Without any language model it still counts the findings."""
    try:
        return chat.ask(body.text, body.lang, [m.model_dump() for m in body.before], body.finding)
    except writer.NoWriter:
        pass
    with db.connect() as con:
        counts = {r["kind"]: r["n"] for r in con.execute("SELECT kind, COUNT(*) n FROM findings GROUP BY kind")}
        top = con.execute("SELECT id, title FROM findings WHERE kind='new' AND review IS NULL ORDER BY "
                          "json_extract(priority,'$.clear')+json_extract(priority,'$.often')+json_extract(priority,'$.unusual') DESC").fetchone()
    return {"type": "summary", "counts": counts, "total": sum(counts.values()), "top": dict(top) if top else None}


@app.get("/api/explain/{finding_id}")
def explain(finding_id: int, lang: str = Query("en", pattern=LANGS), user=Depends(me)):
    with db.connect() as con:
        one(con, finding_id)
    try:
        return chat.explain(finding_id, lang)
    except writer.NoWriter as e:
        raise HTTPException(503, "The writer is not available right now. Check the internet and try again.") from e


@app.post("/api/listen")
def listen(sound: UploadFile = File(...), lang: str = Form("en", pattern=LANGS), user=Depends(me)):
    """Turns a spoken question into text. The recording is deleted right after."""
    body = sound.file.read(8 * 1024 * 1024 + 1)
    if len(body) > 8 * 1024 * 1024:
        raise HTTPException(413, "This recording is too long.")
    path = DATA / f"said_{secrets.token_hex(8)}.part"
    try:
        path.write_bytes(body)
        text, who = voice.hear(path, lang)
    except media.BadFile:
        text, who = "", ""
    except Exception as e:
        logging.getLogger("kurinji").exception("Listening did not work")
        raise HTTPException(503, "Listening does not work right now. You can type for now.") from e
    finally:
        path.unlink(missing_ok=True)
    return {"text": text, "by": who}


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    lang: str = Field("en", pattern=LANGS)


@app.post("/api/say")
def say(body: Say, user=Depends(me)):
    try:
        return FileResponse(voice.say(body.text, body.lang), media_type="audio/mpeg")
    except Exception as e:                        # no internet: the browser uses the voice of the device
        raise HTTPException(503, "The voice needs internet.") from e


# ---------------------------------------------------------------- admin
class NewPerson(BaseModel):
    uid: str = Field(pattern=r"^[a-z0-9._-]{3,30}$")
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(pattern="^(officer|scientist|admin)$")
    area: str = Field("All areas", max_length=80)


class EditPerson(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    role: str | None = Field(None, pattern="^(officer|scientist|admin)$")
    area: str | None = Field(None, max_length=80)
    active: bool | None = None
    new_password: bool = False


@app.get("/api/people")
def people(user=Depends(admin)):
    with db.connect() as con:
        return [person(r) for r in con.execute("SELECT * FROM users ORDER BY id")]


@app.post("/api/people")
def add_person(body: NewPerson, user=Depends(admin)):
    no_demo(user)
    word = security.new_password()
    with db.connect() as con:
        if con.execute("SELECT 1 FROM users WHERE uid=?", (body.uid,)).fetchone():
            raise HTTPException(409, "This user ID is already used.")
        db.insert(con, "users", uid=body.uid, name=body.name.strip(), role=body.role, area=body.area.strip() or "All areas",
                  pw=security.hash_password(word))
        db.alert(con, "people", "New person added", f"{body.name.strip()} can now log in", "people", admin_only=1)
    return {"uid": body.uid, "password": word}


@app.patch("/api/people/{person_id}")
def edit_person(person_id: int, body: EditPerson, user=Depends(admin)):
    no_demo(user)
    if person_id == user["id"] and (body.active is False or (body.role and body.role != "admin")):
        raise HTTPException(409, "You cannot remove your own admin access.")
    change = body.model_dump(exclude_none=True, exclude={"new_password"})
    out = {"ok": True}
    with db.connect() as con:
        row = con.execute("SELECT uid FROM users WHERE id=?", (person_id,)).fetchone()
        if not row:
            raise HTTPException(404, "This person was not found.")
        if body.new_password:
            out["password"] = security.new_password()
            change["pw"] = security.hash_password(out["password"])
            if seed.LOGIN_FILE.exists():                      # a changed password is no longer a demo password
                words = json.loads(seed.LOGIN_FILE.read_text(encoding="utf-8"))
                if words.pop(row["uid"], None):
                    seed.LOGIN_FILE.write_text(json.dumps(words, indent=1), encoding="utf-8")
        if change:
            db.update(con, "users", person_id, **change)
        if body.new_password or body.active is False:
            con.execute("DELETE FROM sessions WHERE user_id=?", (person_id,))
    return out


@app.get("/api/data")
def data(user=Depends(admin)):
    with db.connect() as con:
        n = con.execute("SELECT COUNT(sound) sounds, COUNT(photo) photos, COUNT(lat) places, COUNT(label) labels, "
                        "SUM(sample) samples FROM findings").fetchone()
        cleaned = {r["what"]: r["n"] for r in con.execute("SELECT what, COUNT(*) n FROM cleaned GROUP BY what")}
        return {**dict(n), "cleaned": cleaned, "writer": db.setting(con, "writer", WRITER),
                "test": db.setting(con, "test"), "ai": pipeline.state(), "hide_places": db.setting(con, "hide_places", True)}


@app.post("/api/data")
def add_dataset(files: list[UploadFile] = File(...), user=Depends(admin)):
    no_demo(user)
    uploads = []
    for f in files:
        body = f.file.read(600 * 1024 * 1024 + 1)
        if len(body) > (600 * 1024 * 1024 if (f.filename or "").lower().endswith(".zip") else MAX_FILE):
            raise HTTPException(413, f"{f.filename} is too big.")
        uploads.append((Path(f.filename or "file").name, body))
    return dataset.add(uploads, user["id"])


class Choice(BaseModel):
    writer: str | None = Field(None, pattern="^(gemini|adaption|offline)$")
    hide_places: bool | None = None


@app.patch("/api/data")
def choose(body: Choice, user=Depends(admin)):
    no_demo(user)
    with db.connect() as con:
        for key, value in body.model_dump(exclude_none=True).items():
            db.set_setting(con, key, value)
    return {"ok": True}


@app.delete("/api/samples")
def remove_samples(user=Depends(admin)):
    no_demo(user)
    with db.connect() as con:
        seed.clear_samples(con)
    return {"ok": True}


app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")

if __name__ == "__main__":
    import sys

    import uvicorn
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    host = "0.0.0.0" if "--phone" in sys.argv else "127.0.0.1"
    uvicorn.run(app, host=host, port=8000, log_level="warning")
