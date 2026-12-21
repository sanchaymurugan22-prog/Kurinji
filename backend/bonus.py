"""The Ghost Population bonus mission inside Kurinji: keeps the results ready, makes them again when the data
changes, and locks their fingerprint on Polygon (only the code goes there, like for findings)."""
import hashlib
import logging
import os
import subprocess
import sys
import threading
import time

from ai import ghost

from . import chain, db

log = logging.getLogger("kurinji")
MARK = b"KURINJIG"
_run = threading.Lock()
state = {"busy": False, "step": "", "error": ""}
_cache = {"at": None, "r": None}


def data_mark(plain=True):
    """A code for the six data files, so the results are made again only when the data changed.
    Line endings are ignored, because Git on Windows and on Linux can write them differently."""
    h = hashlib.sha256()
    for p in sorted(ghost.DATA.glob("*")):
        if p.suffix.lower() in (".csv", ".zip"):
            body = p.read_bytes()
            h.update(p.name.encode())
            h.update(body.replace(b"\r\n", b"\n") if plain and p.suffix.lower() == ".csv" else body)
    return h.hexdigest()


def results():
    p = ghost.OUT / "ghost_results.json"
    if not p.exists():
        return None
    at = p.stat().st_mtime_ns
    if _cache["at"] != at:
        _cache["r"], _cache["at"] = ghost.load(), at
    return _cache["r"]


def run():
    """Makes the results again. Takes a few minutes, so it runs as its own low-priority program:
    the app keeps answering at full speed meanwhile."""
    if not _run.acquire(blocking=False):
        return False
    state.update(busy=True, step="Starting", error="")

    def go():
        try:
            cmd = [sys.executable, "-u", "-m", "ai.ghost"]
            if os.name != "nt":
                cmd = ["nice", "-n", "15"] + cmd
            job = subprocess.Popen(cmd, cwd=ghost.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   encoding="utf-8", errors="replace", env={**os.environ, "OMP_NUM_THREADS": "1", "PYTHONUTF8": "1"})
            for line in job.stdout:
                if line.strip():
                    state["step"] = line.strip()[:200]
            if job.wait() != 0:
                raise RuntimeError(state["step"])
            r = ghost.load()
            r["data_mark"] = data_mark()
            ghost.save(r)
            state.update(busy=False, step="")
            with db.connect() as con:                     # a change in the database also refreshes the website
                db.set_setting(con, "ghost_made", r["made"])
            log.info("Ghost population: results ready, %s of CAL answers right", f"{r['check']['ours']['accuracy']:.1%}")
        except Exception as e:
            log.warning("Ghost population could not be worked out: %s", e)
            state["error"] = "The results could not be made. Check that the six data files are in bonus/data."
        finally:
            state.update(busy=False, step="")
            _run.release()
    threading.Thread(target=go, name="kurinji-ghost", daemon=True).start()
    return True


def start():
    """At start: make the results if they are missing or the data changed."""
    try:
        if not any(ghost.DATA.glob("*.csv")) and not any(ghost.DATA.glob("*.zip")):
            log.info("Ghost population: no data in bonus/data")
            return
        r = results()
        if not r:
            run()
        elif r.get("data_mark") not in (data_mark(), data_mark(plain=False)):
            # Ready results are kept, so a restart never makes the AI computer slow. A scientist can press
            # "Work it out again" on the Ghost screen after changing the data.
            log.warning("Ghost population: the data files changed after the results were made. Press Work it out again to update them.")
        else:
            log.info("Ghost population: results ready")
    except Exception as e:
        log.warning("Ghost population could not start: %s", e)


# ---------------------------------------------------------------- what the screen gets
LABEL_CODES = ["real_loss", "ghost", "false_gain", "real_gain", "unsure", "steady_there", "steady_absent"]


def view(role=None):
    """Everything the Ghost screen shows, small enough for one website page."""
    r = results()
    out = {"ready": bool(r), "busy": state["busy"], "step": state["step"], "error": state["error"]}
    if not r:
        return out
    sites = [s["site"] for s in r["sites"]]
    pc = lambda x: round(x * 100)
    cells = [[sites.index(c["site"]), ghost.SP_ORDER.index(c["species"]), LABEL_CODES.index(c["label"]),
              [pc(x) for x in c["there"]], [pc(x) for x in c["low"]], [pc(x) for x in c["high"]],
              pc(c["loss"]), [pc(x) for x in c["loss_range"]], pc(c["gain"]), [-1 if x is None else x for x in c["raw"]]]
             for c in r["cells"]]
    with db.connect() as con:
        locked = db.setting(con, "ghost_lock") or {}
    out.update({k: r[k] for k in ("made", "data", "check", "regions", "species", "waves", "machines", "plan", "sites", "rounds", "fingerprint")})
    out.update(cells=cells, labels=LABEL_CODES, waves_names=ghost.WAVES, species_names=ghost.SP_ORDER,
               tx=locked.get("tx") if locked.get("fp") == r["fingerprint"] else None, locked_at=locked.get("at") if locked.get("fp") == r["fingerprint"] else None)
    return out


# ---------------------------------------------------------------- Polygon
def lock():
    """Puts the fingerprint of the results on Polygon, so nobody can change them after the deadline unseen."""
    r = results()
    if not r:
        raise chain.NoChain("The results are not ready yet.")
    with db.connect() as con:
        had = db.setting(con, "ghost_lock") or {}
    if had.get("fp") == r["fingerprint"] and had.get("tx"):
        return had
    with chain._one:
        w = chain.connect()
        me = chain.wallet(w)
        tip = max(w.eth.max_priority_fee, w.to_wei(30, "gwei"))
        tx = {"chainId": w.eth.chain_id, "from": me.address, "to": me.address, "value": 0,
              "data": "0x" + (MARK + bytes.fromhex(r["fingerprint"])).hex(), "nonce": w.eth.get_transaction_count(me.address),
              "maxPriorityFeePerGas": tip, "maxFeePerGas": w.eth.get_block("latest")["baseFeePerGas"] * 2 + tip, "type": 2}
        if w.eth.get_balance(me.address) < 30000 * tx["maxFeePerGas"]:
            raise chain.NoChain("The test wallet is empty. Get free test POL from the faucet.")
        tx["gas"] = int(w.eth.estimate_gas(tx) * 1.1)
        signed = me.sign_transaction(tx)
        w.eth.send_raw_transaction(signed.raw_transaction)
        name = "0x" + signed.hash.hex().removeprefix("0x")
        answer = w.eth.wait_for_transaction_receipt(name, timeout=90, poll_latency=2)
        if answer["status"] != 1:
            raise chain.NoChain("Polygon did not accept the record. Try again in a minute.")
    done = {"tx": name, "fp": r["fingerprint"], "at": db.now()}
    with db.connect() as con:
        db.set_setting(con, "ghost_lock", done)
    return done


def check():
    """Reads the record back from Polygon and compares it with the results as they are now."""
    r = results()
    with db.connect() as con:
        had = db.setting(con, "ghost_lock") or {}
    if not r or not had.get("tx"):
        return "none"
    w = chain.connect()
    record = w.eth.get_transaction(had["tx"])
    ours = os.environ.get("WALLET_ADDRESS", "").strip().lower()
    same = bytes(record["input"]) == MARK + bytes.fromhex(r["fingerprint"]) and (not ours or record["from"].lower() == ours)
    return "same" if same else "different"
