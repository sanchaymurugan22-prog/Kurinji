"""Starts the animal models in their own program and asks them questions."""
import base64
import json
import logging
import os
import secrets
import subprocess
import threading
import time
from multiprocessing.connection import Listener

import numpy as np

from backend.config import DATA, PROJECT, SOLUTION

log = logging.getLogger("kurinji")
PYTHON = PROJECT / "Tools" / "wild" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
PYTHON = os.environ.get("KURINJI_WILD", PYTHON)
WORKER = os.environ.get("KURINJI_WORKER", SOLUTION / "ai" / "wild_worker.py")
LOG = DATA / "models.log"


class NoModels(RuntimeError):
    """The animal models cannot be used right now."""


class Models:
    def __init__(self):
        self.lock = threading.RLock()
        self.line = self.process = None
        self.state = {"step": "off"}
        self.tries = 0

    def start(self):
        """Loads the models. The first time after a restart this takes about a minute."""
        with self.lock:
            if self.line:
                return
            if not os.path.exists(PYTHON):
                raise NoModels("Tools/wild was not found")
            if self.tries >= 3:
                raise NoModels(self.state.get("why", "The animal models stopped"))
            self.tries += 1
            self.state = {"step": "loading"}
            word = secrets.token_bytes(24)
            with Listener(("127.0.0.1", 0), authkey=word) as door, open(LOG, "ab") as out:
                env = {**os.environ, "KURINJI_LINE": word.hex(), "PYTHONUTF8": "1"}
                for key in list(env):                          # the models do not need any of the keys
                    if key.endswith(("_KEY", "_PRIVATE_KEY")) or key.startswith("WALLET"):
                        del env[key]
                self.process = subprocess.Popen([str(PYTHON), str(WORKER), str(door.address[1])], stdin=subprocess.DEVNULL, stdout=out,
                                                stderr=out, env=env, cwd=str(DATA), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                door._listener._socket.settimeout(1)
                for _ in range(180):                           # up to three minutes to open
                    try:
                        self.line = door.accept()
                        break
                    except TimeoutError:
                        if self.process.poll() is not None:
                            break
                if not self.line:
                    self._broken("The animal models could not start")
                    raise NoModels(self.state["why"])
            while self.state["step"] != "ready":
                self.state = self._hear(600)
            for key in ("photo_error", "sound_error"):
                if self.state.get(key):
                    log.error("Animal models: %s. See data/models.log", self.state[key])
            log.info("Animal models are ready (photos on %s)", self.state.get("photo", "nothing"))

    def _broken(self, why):
        if self.process and self.process.poll() is None:
            self.process.kill()
        if self.line:
            self.line.close()
        self.line = None
        self.state = {"step": "off", "why": why}

    def _hear(self, seconds):
        try:
            if not self.line.poll(seconds):
                raise EOFError
            return json.loads(self.line.recv_bytes())
        except (EOFError, OSError) as e:
            self._broken("The animal models stopped")
            raise NoModels(self.state["why"]) from e

    def ask(self, **words):
        with self.lock:
            self.start()
            try:
                self.line.send_bytes(json.dumps(words).encode())
            except OSError as e:
                self._broken("The animal models stopped")
                raise NoModels("The animal models stopped") from e
            answer = self._hear(300)
            if "error" in answer:
                log.error("Animal models: %s", answer["error"])
                if words["do"] == "sound" and "no sound" not in answer["error"]:
                    self._broken("The sound model stopped")
                raise NoModels(answer["error"])
            self.tries = 0
            return answer

    def photo(self, path):
        return self.ask(do="photo", path=str(path))

    def sound(self, path):
        return self.ask(do="sound", path=str(path))

    def lives(self, lat, lon, week):
        key = (round(lat, 1), round(lon, 1), week)
        if key not in self._lives:
            got = self.ask(do="lives", lat=key[0], lon=key[1], week=week)
            self._lives[key] = ({n.split("_")[0].lower(): p for n, p in got["here"].items()}, {n.lower() for n in got["all"]})
        return self._lives[key]
    _lives = {}

    def names(self):
        """Every animal that the photo model and the sound model can name."""
        if not self._names:
            got = self.ask(do="names")
            self._names = {k: set(got[k]) for k in ("photo", "sound")}
        return self._names
    _names = None


def code(text):
    """The packed meaning code -> numbers."""
    return np.frombuffer(base64.b64decode(text), np.float16).astype(np.float32)


models = Models()


def warm():
    """Loads the models in the background when Kurinji starts."""
    def go():
        start = time.time()
        try:
            models.start()
            log.info("Loaded in %d seconds", time.time() - start)
        except NoModels as e:
            log.error("Animal models are off: %s", e)
    threading.Thread(target=go, daemon=True, name="kurinji-models").start()
