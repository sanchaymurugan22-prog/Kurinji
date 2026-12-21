"""Digital fingerprints. If one letter, photo or sound changes, the fingerprint no longer matches."""
import hashlib
import json

from . import media
from .config import FILES


def facts(f):
    """The parts of a finding that must never change after it is added."""
    files = {}
    for key in ("photo", "sound"):
        if f[key]:
            path = FILES / f[key]
            files[key] = media.sha(path) if path.exists() else "missing"
    return json.dumps({"finding": f["id"], "place": f["place"], "time": f["taken_at"], "added": f["created"], **files},
                      sort_keys=True, ensure_ascii=False).encode()


def make(f):
    text = facts(f)
    return hashlib.sha256(text).hexdigest(), hashlib.sha3_256(text).hexdigest()


def check(f):
    return make(f) == (f["fp256"], f["fp3"])
