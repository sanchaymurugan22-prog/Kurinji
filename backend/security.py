"""Passwords and login. Passwords are never stored, only a scrypt hash of them."""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta

from fastapi import Cookie, Depends, HTTPException

from . import db

DAYS = 7
_fails = {}


def hash_password(password):
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${key.hex()}"


def check_password(password, stored):
    salt, key = stored.split("$")
    made = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(made.hex(), key)


def new_password():
    return "-".join(secrets.token_hex(2) for _ in range(3))


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


_nobody = hash_password(secrets.token_hex(8))


def login(uid, password):
    tries = [t for t in _fails.get(uid, []) if time.time() - t < 300]
    if len(tries) >= 8:
        raise HTTPException(429, "Too many wrong tries. Wait 5 minutes and try again.")
    with db.connect() as con:
        user = con.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone()
        good = check_password(password, user["pw"] if user else _nobody)
        if not (user and good and user["active"]):
            _fails[uid] = tries + [time.time()]
            raise HTTPException(401, "Wrong user ID or password.")
        _fails.pop(uid, None)
    return open_session(user["id"])


def open_session(user_id, days=DAYS):
    """A new login for a person whose password (or Firebase login) was already checked."""
    token = secrets.token_urlsafe(32)
    with db.connect() as con:
        con.execute("DELETE FROM sessions WHERE expires<?", (db.now(),))
        con.execute("INSERT INTO sessions VALUES(?,?,?)", (
            _token_hash(token), user_id, (datetime.now() + timedelta(days=days)).isoformat()))
        con.execute("UPDATE users SET last_seen=? WHERE id=?", (db.now(), user_id))
    return token


def logout(token):
    with db.connect() as con:
        con.execute("DELETE FROM sessions WHERE token=?", (_token_hash(token),))


def me(kurinji: str | None = Cookie(None)):
    """The person who is logged in. Every private address depends on this."""
    if kurinji:
        with db.connect() as con:
            row = con.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token=? AND s.expires>? AND u.active=1", (_token_hash(kurinji), db.now())).fetchone()
            if row:
                return dict(row)
    raise HTTPException(401, "Please log in.")


def need(*roles):
    def check(user=Depends(me)):
        if user["role"] not in roles:
            raise HTTPException(403, "Your role cannot do this.")
        return user
    return check
