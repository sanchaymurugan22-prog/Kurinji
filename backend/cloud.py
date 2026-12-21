"""Firebase: the same Kurinji as a website, with Firebase login, database and hosting.

The animal AI is too heavy for Firebase, so it runs on its own computer (the station). That is a Google Cloud computer
for the real website (see the folder cloud), or any laptop with a Firebase key.
  - Everything people may see is copied from here to Firestore, so the website also works when the station is off.
  - Everything people do on the website comes here as a "request", is done by the same code as on this computer,
    with the same checks of who may do what, and the answer goes back through Firestore.
Without a Firebase key, or without internet, Kurinji works as before, only on this computer.
"""
import asyncio
import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av
import httpx
import numpy as np

from ai.species import WORDS

from . import db, media, pipeline, proof, security
from .config import DB_FILE, FILES, PROJECT

log = logging.getLogger("kurinji")
logging.getLogger("httpx").setLevel(logging.WARNING)
PART = 900_000                  # Firestore keeps at most 1 MB in one document
MAIL = "kurinji-india.web.app"  # Firebase wants an e-mail address, so officer01 becomes officer01@...; no mail is ever sent
NOT_HERE = re.compile(r"^/api/(login|logout|demo|data$)")
WAITS_LONG = re.compile(r"^/api/findings$")
QUIET = re.compile(r"^/api/(ask|listen|say|explain)")
store = None


def key_file():
    """The private Firebase key of a laptop, in Ooty Hacks\\Keys. It never goes to GitHub.
    On Google Cloud no key is needed, because that computer has its own right to write (KURINJI_CLOUD = the project name)."""
    if os.environ.get("KURINJI_CLOUD", "").strip():
        return "google cloud"
    for path in sorted((PROJECT / "Keys").glob("*.json")):
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("type") == "service_account":
                return path
        except (OSError, ValueError):
            continue


# ---------------------------------------------------------------- Firebase itself
class Firebase:
    """The few things we need from Firebase, in one place."""

    def __init__(self, key):
        import firebase_admin
        from firebase_admin import auth, credentials, firestore
        place = os.environ.get("KURINJI_CLOUD", "").strip()
        app = firebase_admin.initialize_app(credentials.ApplicationDefault(), {"projectId": place}) if place else \
            firebase_admin.initialize_app(credentials.Certificate(str(key)))
        self.auth, self.fs, self.db = auth, firestore, firestore.client(app)
        self.project, self.watcher = app.project_id, None

    def write(self, docs):
        """docs = {path: facts, or None to delete}. All of them arrive together, or none."""
        batch = self.db.batch()
        for path, facts in docs.items():
            ref = self.db.document(path)
            batch.delete(ref) if facts is None else batch.set(ref, facts)
        batch.commit(timeout=60)

    def answer(self, path, facts):
        self.db.document(path).update(facts, timeout=60)

    def read(self, path):
        return self.db.document(path).get(timeout=30).to_dict()

    def everything(self):
        """The names of all documents that an earlier Kurinji left in Firestore."""
        return [f"{c}/{d.id}" for c in ("findings", "exact", "pages", "people", "files") for d in self.db.collection(c).list_documents(timeout=60)]

    def strangers(self, uids):
        """Closes logins that an earlier Kurinji made and this one does not know."""
        for u in self.auth.list_users().iterate_all():
            if (u.email or "").endswith("@" + MAIL) and u.uid not in uids:
                self.auth.delete_user(u.uid)

    def logins(self):
        """The user IDs that have a login on Firebase now."""
        return {u.uid for u in self.auth.list_users().iterate_all()}

    def requests(self, state):
        from google.cloud.firestore_v1.base_query import FieldFilter
        return [d.id for d in self.db.collection("requests").where(filter=FieldFilter("state", "==", state)).limit(200).stream(timeout=30)]

    def watch(self, call):
        from google.cloud.firestore_v1.base_query import FieldFilter
        if self.watcher:
            self.watcher.unsubscribe()
        asked = self.db.collection("requests").where(filter=FieldFilter("state", "==", "new"))
        self.watcher = asked.on_snapshot(lambda docs, changes, at: [call(c.document.id) for c in changes if c.type.name == "ADDED"])

    def watching(self):
        return bool(self.watcher and self.watcher.is_active)

    def beat(self, on=True):
        self.db.document("station/status").set({"on": on, "seen": self.fs.SERVER_TIMESTAMP, "ai": pipeline.state()}, timeout=30)

    def people(self, users):
        """Copies the logins. Firebase understands our scrypt hashes, so nobody's password has to be known or sent."""
        a = self.auth
        a.delete_users([u["uid"] for u in users])       # a changed login is made again, which also ends its old logins
        out = a.import_users([a.ImportUserRecord(
            uid=u["uid"], email=f"{u['uid']}@{MAIL}", display_name=u["name"], disabled=not u["active"], custom_claims={"role": u["role"]},
            password_salt=bytes.fromhex(u["pw"].split("$")[0]), password_hash=bytes.fromhex(u["pw"].split("$")[1])) for u in users],
            hash_alg=a.UserImportHash.standard_scrypt(memory_cost=2**14, parallelization=1, block_size=8, derived_key_length=64))
        for problem in out.errors:
            log.warning("Firebase did not take the login of %s: %s", users[problem.index]["uid"], problem.reason)
        return not out.errors


# ---------------------------------------------------------------- what the website shows
class Pages:
    """Builds what each role may see, with the same functions that answer on this computer."""

    def __init__(self, views):
        self.v, self.same = views, {}

    def proof(self, f):
        """Checks the fingerprint again only when the facts or the files changed, because big files take time."""
        files = [(FILES / f[k]).stat().st_mtime_ns if f[k] and (FILES / f[k]).exists() else 0 for k in ("photo", "sound")]
        mark = (f["fp256"], f["place"], f["taken_at"], f["created"], *files)
        if self.same.get(f["id"], (None,))[0] != mark:
            self.same[f["id"]] = (mark, proof.check(f))
        return {"id": f["id"], "title": f["title"], "same": self.same[f["id"]][1], "sha256": f["fp256"], "sha3": f["fp3"],
                "created": f["created"], "tx": f["tx"], "locked_at": f["locked_at"]}

    def all(self):
        who = {r: {"id": 0, "uid": "", "name": "", "role": r, "prefs": "{}"} for r in ("officer", "scientist", "admin")}
        v, out = self.v, {}
        with db.connect() as con:
            for row in con.execute("SELECT * FROM findings"):
                f = db.unpack(row)
                extra = {"proof": self.proof(f), "told": f["told"] or {}}
                safe = v["show"](row, who["officer"], con, full=True)
                out[f"findings/{f['id']}"] = {**safe, **extra}
                if safe["hidden"]:                       # the exact place, only for scientists and admins
                    out[f"exact/{f['id']}"] = {**v["show"](row, who["scientist"], con, full=True), **extra}
            users = [dict(r) for r in con.execute("SELECT * FROM users")]
        for side, role in (("officer", "officer"), ("staff", "scientist")):
            for name in ("findings", "map", "groups"):
                self.page(out, f"{side}-{name}", v[name](who[role]))
        self.page(out, "all-alerts", v["alerts"](who["officer"]))
        self.page(out, "all-animals", WORDS)
        if "ghost" in v:
            self.page(out, "all-ghost", v["ghost"](who["officer"]))
        for name in ("alerts", "people", "data"):
            self.page(out, f"admin-{name}", v[name](who["admin"]))
        for u in users:
            if u["active"]:
                mine = {k: x for k, x in v["me"](u).items() if k != "animals"}
                out[f"people/{u['uid']}"] = {"json": json.dumps(mine, ensure_ascii=False)}
        return out, users

    @staticmethod
    def page(out, name, data):
        """One screen is one document, so opening it costs one read. A very long one gets more documents."""
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        parts = [text[i:i + PART // 3] for i in range(0, len(text), PART // 3)] or [""]
        for i, part in enumerate(parts):
            out[f"pages/{name}" + (f"-{i + 1}" if i else "")] = {"json": part, "parts": len(parts)}


def plain(x):
    """Firestore does not keep a list inside a list, so such parts are kept as text."""
    return {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v) for k, v in x.items()}


def small(part, source):
    """A light copy of a file for the website, without the hidden details that phones write into photos."""
    from PIL import Image, ImageOps
    if part == "sound":
        return small_sound(source), "audio/mpeg"
    with Image.open(source) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail({"thumb": (320, 320), "photo": (1280, 1280)}.get(part, (1200, 400)))
        for quality in (80, 65, 45, 30):
            box = io.BytesIO()
            im.save(box, "JPEG", quality=quality)
            if box.tell() < PART:
                break
    return box.getvalue(), "image/jpeg"


def small_sound(source):
    x = media.read_sound(source, 24000)
    x = x[:24000 * 420]                                    # at most 7 minutes
    rate = int(np.clip(PART * 7.6 / (len(x) / 24000), 16000, 56000) // 8000 * 8000)
    box = io.BytesIO()
    with av.open(box, "w", format="mp3") as out:
        stream = out.add_stream("libmp3lame", rate=24000, layout="mono")
        stream.bit_rate = rate
        for i in range(0, len(x), 24000):
            frame = av.AudioFrame.from_ndarray((np.clip(x[None, i:i + 24000], -1, 1) * 32767).astype(np.int16), format="s16", layout="mono")
            frame.sample_rate, frame.pts = 24000, i
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return box.getvalue()


# ---------------------------------------------------------------- keeping the website up to date
class Station:
    def __init__(self, fire, app, views):
        self.fire, self.app, self.pages = fire, app, Pages(views)
        self.one, self.busy, self.ended = threading.Lock(), set(), threading.Event()
        self.hands, self.done, self.checked = ThreadPoolExecutor(4, "kurinji-web"), [], False
        with db.connect() as con:
            con.execute("CREATE TABLE IF NOT EXISTS cloud(path TEXT PRIMARY KEY, sha TEXT NOT NULL)")

    def known(self, like):
        with db.connect() as con:
            return dict(con.execute("SELECT path, sha FROM cloud WHERE path GLOB ?", (like,)).fetchall())

    def remember(self, marks):
        with db.connect() as con:
            for path, sha in marks.items():
                if sha is None:
                    con.execute("DELETE FROM cloud WHERE path=?", (path,))
                else:
                    con.execute("INSERT OR REPLACE INTO cloud VALUES(?,?)", (path, sha))

    def publish(self):
        """Sends only what changed since the last time."""
        with self.one:
            if not self.known("*"):                        # a fresh data folder: what is still on the website is old
                self.remember(dict.fromkeys(self.fire.everything(), "old"))
                with db.connect() as con:
                    self.fire.strangers({r["uid"] for r in con.execute("SELECT uid FROM users")})
            docs, users = self.pages.all()
            docs = {p: plain(d) for p, d in docs.items()}
            marks = {p: hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest() for p, d in docs.items()}
            had = {p: s for p, s in self.known("*").items() if not p.startswith(("files/", "login/"))}
            logins = {f"login/{u['uid']}": hashlib.sha1(json.dumps([u[k] for k in ("uid", "name", "role", "pw", "active")]).encode()).hexdigest() for u in users}
            old = self.known("login/*")
            new = [u for u in users if old.get(f"login/{u['uid']}") != logins[f"login/{u['uid']}"]]
            if not self.checked:                           # once per start: a login that went missing on Firebase is made again
                try:
                    there = self.fire.logins()
                    new += [u for u in users if u["uid"] not in there and u not in new]
                    self.checked = True
                except Exception as e:
                    log.warning("Could not list the Firebase logins: %s", e)
            if new and self.fire.people(new):
                self.remember({f"login/{u['uid']}": logins[f"login/{u['uid']}"] for u in new})
            change = {p: docs[p] for p in docs if had.get(p) != marks[p]} | {p: None for p in had if p not in docs}
            for group in packs(change):
                self.fire.write(group)
                self.remember({p: marks.get(p) for p in group})
            return len(change)

    def files(self):
        """Sends light copies of photos and sounds, newest first. Returns how many are still waiting."""
        with db.connect() as con:
            rows = con.execute("SELECT id, photo, sound, spectro FROM findings ORDER BY sample DESC, id DESC").fetchall()
        had, want = self.known("files/*"), {}
        for part in ("thumb", "photo", "spectro", "sound"):
            for r in rows:
                name = (r["photo"] or r["spectro"]) if part == "thumb" else r[part]
                if name and (FILES / name).exists():
                    want[f"files/{r['id']}-{part}"] = (part, name, f"{name} {(FILES / name).stat().st_mtime_ns}")
        gone = [p for p in had if p not in want]
        for group in packs(dict.fromkeys(gone)):
            self.fire.write(group)
            self.remember(group)
        todo = [p for p in want if had.get(p) != want[p][2]]
        group, size = {}, 0
        for path in todo[:40]:
            part, name, mark = want[path]
            try:
                data, kind = small(part, FILES / name)
            except Exception as e:
                log.warning("A light copy of %s could not be made: %s", name, type(e).__name__)
                self.remember({path: mark})
                continue
            if group and size + len(data) > 6_000_000:
                break
            group[path], size = {"data": data, "type": kind}, size + len(data)
        if group:
            self.fire.write(group)
            self.remember({p: want[p][2] for p in group})
        return max(0, len(todo) - len(group))

    # ------------------------------------------------------------ requests from the website
    def take(self, rid):
        if rid not in self.busy:
            self.busy.add(rid)
            self.hands.submit(self.work, rid)

    def work(self, rid):
        path = f"requests/{rid}"
        try:
            q = self.fire.read(path)
            if not q or q.get("state") != "new":
                return
            status, body, kind = self.serve(rid, q)
            facts = {"state": "done", "status": status, "type": kind}
            facts["data" if kind.startswith("audio/") else "json"] = body if kind.startswith("audio/") else body.decode()
            self.fire.answer(path, facts)
            self.done.append((time.time(), rid, int(q.get("parts") or 0)))
        except Exception as e:
            log.warning("A request from the website could not be answered: %s", type(e).__name__)
        finally:
            self.busy.discard(rid)

    def serve(self, rid, q):
        """Does what the website asked, through the same addresses as on this computer. The role is read from our own database."""
        say = lambda status, text: (status, json.dumps({"detail": text}).encode(), "application/json")
        where, method = str(q.get("path", "")), str(q.get("method", ""))
        bare = where.split("?")[0]
        if method not in ("GET", "POST", "PATCH", "DELETE") or not bare.startswith("/api/") or ".." in where or (NOT_HERE.match(bare) and method != "PATCH"):
            return say(403, "This can be done only at the Kurinji computer.")
        age = time.time() - q["at"].timestamp() if q.get("at") else 0
        if age > 180 and not (method == "POST" and WAITS_LONG.match(bare)):
            return say(504, "This took too long. Try again.")
        with db.connect() as con:
            user = con.execute("SELECT id FROM users WHERE uid=? AND active=1", (str(q.get("by", "")),)).fetchone()
        if not user:
            return say(401, "Please log in.")
        more = {}
        if q.get("json"):
            more["json"] = json.loads(q["json"])
        if q.get("form"):
            more["data"] = json.loads(q["form"])
        if q.get("files"):
            more["files"] = []
            for f in json.loads(q["files"])[:2]:
                body = b"".join(bytes(self.fire.read(f"requests/{rid}/parts/{n}")["data"]) for n in range(int(f["from"]), int(f["to"])))
                more["files"].append((str(f["field"]), (str(f["name"])[-120:], body, str(f["type"])[:60])))
        token = security.open_session(user["id"])
        try:
            reply = asyncio.run(self.call(method, where, token, more))
        finally:
            security.logout(token)
        if method != "GET" and not QUIET.match(bare) and reply.status_code < 400:
            self.publish()                                 # so that the next screen already shows the change
        kind = reply.headers.get("content-type", "application/json").split(";")[0]
        return reply.status_code, reply.content, kind

    async def call(self, method, where, token, more):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://kurinji", cookies={"kurinji": token}, timeout=150) as web:
            return await web.request(method, where, **more)

    # ------------------------------------------------------------ the three loops
    def keep_pages(self):
        eye, seen, told = sqlite3.connect(DB_FILE, check_same_thread=False), None, False
        while not self.ended.is_set():
            try:
                now = eye.execute("PRAGMA data_version").fetchone()[0], pipeline.state()
                if now != seen:
                    self.publish()
                    seen = now
                    if not told:
                        told = True
                        log.info("The website is up to date: https://%s.web.app", self.fire.project)
            except Exception as e:
                self.pause("The website could not be updated", e)
            self.ended.wait(1.5)

    def keep_files(self):
        said = None
        while not self.ended.is_set():
            left, wait = 0, 5
            try:
                left = self.files()
                if left and (said is None or left <= said - 100):
                    log.info("Photos and sounds still to copy to the website: %s", left)
                    said = left
                elif not left and said is not None:
                    log.info("All photos and sounds are on the website")
                    said = None
                wait = .2 if left else 5
            except Exception as e:
                self.pause("Files could not be copied to the website", e)
            self.ended.wait(wait)

    def keep_watch(self):
        first = True
        while not self.ended.is_set():
            try:
                self.fire.beat()
                if first:
                    for rid in self.fire.requests("done"):
                        self.fire.write({f"requests/{rid}": None})
                    first = False
                if not self.fire.watching():
                    self.fire.watch(self.take)
                for rid in self.fire.requests("new"):      # a second look, in case the line was cut
                    self.take(rid)
                old = [d for d in self.done if time.time() - d[0] > 120]
                for item in old:
                    self.fire.write({f"requests/{item[1]}": None, **{f"requests/{item[1]}/parts/{n}": None for n in range(item[2])}})
                    self.done.remove(item)
            except Exception as e:
                self.pause("The website line is down", e)
            self.ended.wait(60)

    def pause(self, what, e):
        log.warning("%s: %s. Trying again in 30 seconds", what, str(e).split("\n")[0][:160] or type(e).__name__)
        self.ended.wait(30)

    def start(self):
        for loop in (self.keep_pages, self.keep_files, self.keep_watch):
            threading.Thread(target=loop, daemon=True, name=f"kurinji-{loop.__name__}").start()

    def stop(self):
        self.ended.set()
        try:
            self.fire.beat(False)
        except Exception:
            pass


def packs(docs, most=150, size=6_000_000):
    """Splits the documents into groups that Firestore accepts at once."""
    group, weight = {}, 0
    for path, facts in docs.items():
        w = len(json.dumps(facts, default=str)) if facts else 100
        if group and (len(group) >= most or weight + w > size):
            yield group
            group, weight = {}, 0
        group[path], weight = facts, weight + w
    if group:
        yield group


def start(app, views):
    """Called when Kurinji starts. Does nothing when there is no Firebase key."""
    global store
    key = key_file()
    if not key:
        log.info("No Firebase key in Keys, so Kurinji runs only on this computer")
        return None
    try:
        store = Station(Firebase(key), app, views)
        store.start()
    except Exception as e:
        log.warning("Firebase could not start: %s", e)
    return store
