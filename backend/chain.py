"""Locks fingerprints on the Polygon blockchain (Amoy test network, no real money).

Many findings share one record: their fingerprints are joined two by two until one code is left (a Merkle tree).
Only that one code goes to Polygon. Each finding keeps its path, so it can be checked by itself.
"""
import hashlib
import logging
import os
import threading
import time

from . import db, proof

log = logging.getLogger("kurinji")
RPCS = ["https://polygon-amoy.drpc.org", "https://rpc-amoy.polygon.technology"]
CHAIN = 80002
MARK = b"KURINJI1"
_one = threading.Lock()
_wake = threading.Event()


class NoChain(RuntimeError):
    """Polygon cannot be used right now."""


def leaf(sha256, sha3):
    return hashlib.sha256(b"\x00" + bytes.fromhex(sha256) + bytes.fromhex(sha3)).digest()


def join(a, b):
    return hashlib.sha256(b"\x01" + min(a, b) + max(a, b)).digest()


def tree(leaves):
    """The one code for all leaves, and the path for each of them."""
    paths, level, at = [[] for _ in leaves], list(leaves), list(range(len(leaves)))
    while len(level) > 1:
        for i, spot in enumerate(at):
            mate = spot ^ 1
            if mate < len(level):
                paths[i].append(level[mate].hex())
            at[i] = spot // 2
        level = [join(level[i], level[i + 1]) if i + 1 < len(level) else level[i] for i in range(0, len(level), 2)]
    return level[0], paths


def walk(start, path):
    for other in path or []:
        start = join(start, bytes.fromhex(other))
    return start


def connect():
    """A working door to Polygon."""
    from web3 import Web3
    from web3.middleware import ExtraDataToPOAMiddleware
    for url in RPCS:
        try:
            w = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 15}))
            w.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
            if w.eth.chain_id == CHAIN:
                return w
        except Exception as e:
            log.info("%s did not answer: %s", url, type(e).__name__)
    raise NoChain("Polygon cannot be reached. Check the internet.")


def wallet(w):
    key = os.environ.get("WALLET_PRIVATE_KEY", "").strip()
    if not key:
        raise NoChain("The Polygon wallet is not set up.")
    try:
        return w.eth.account.from_key(key)
    except Exception:
        raise NoChain("The Polygon wallet is not set up.") from None        # the key must never appear in a message


def finish(w, wait=90):
    """Looks for a record that was sent earlier, and writes it into the findings when Polygon has accepted it."""
    from web3.exceptions import TimeExhausted, TransactionNotFound
    with db.connect() as con:
        sent = db.setting(con, "sent_lock")
    if not sent:
        return True
    try:
        answer = w.eth.wait_for_transaction_receipt(sent["tx"], timeout=wait, poll_latency=2)
    except (TimeExhausted, TransactionNotFound):
        if time.time() - sent["at"] > 1800:                                 # lost: allow a new try
            with db.connect() as con:
                db.set_setting(con, "sent_lock", None)
        return False
    with db.connect() as con:
        if answer["status"] == 1:
            for fid, path in sent["paths"].items():
                db.update(con, "findings", int(fid), tx=sent["tx"], locked_at=db.now(), path=path)
            log.info("%d findings are locked on Polygon", len(sent["paths"]))
        db.set_setting(con, "sent_lock", None)
    return answer["status"] == 1


def lock(only=None, open_door=connect):
    """Sends one record for all findings that are not locked yet, or for the given ones."""
    with _one:
        with db.connect() as con:
            waiting = db.setting(con, "sent_lock")
        w = open_door() if waiting else None
        if waiting and not finish(w):
            return False
        with db.connect() as con:
            rows = con.execute("SELECT id, fp256, fp3 FROM findings WHERE tx IS NULL AND fp256 IS NOT NULL AND (sample=0 OR id=?) ORDER BY id LIMIT 2000",
                               (only,)).fetchall()
        if not rows:
            return True
        w = w or open_door()
        me = wallet(w)
        root, paths = tree([leaf(r["fp256"], r["fp3"]) for r in rows])
        tip = max(w.eth.max_priority_fee, w.to_wei(30, "gwei"))
        tx = {"chainId": w.eth.chain_id, "from": me.address, "to": me.address, "value": 0, "data": "0x" + (MARK + root).hex(),
              "nonce": w.eth.get_transaction_count(me.address), "maxPriorityFeePerGas": tip,
              "maxFeePerGas": w.eth.get_block("latest")["baseFeePerGas"] * 2 + tip, "type": 2}
        if w.eth.get_balance(me.address) < 30000 * tx["maxFeePerGas"]:
            raise NoChain("The test wallet is empty. Get free test POL from the faucet.")
        tx["gas"] = int(w.eth.estimate_gas(tx) * 1.1)
        from web3.exceptions import Web3RPCError
        signed = me.sign_transaction(tx)
        name = "0x" + signed.hash.hex().removeprefix("0x")
        with db.connect() as con:                                           # written down before it is sent, so it is never sent twice
            db.set_setting(con, "sent_lock", {"tx": name, "at": time.time(), "paths": {r["id"]: p for r, p in zip(rows, paths)}})
        try:
            w.eth.send_raw_transaction(signed.raw_transaction)
        except Web3RPCError:                                                # Polygon said no. After a lost connection it may still arrive
            with db.connect() as con:
                db.set_setting(con, "sent_lock", None)
            raise
        return finish(w)


def check(f, open_door=connect):
    """Reads the record back from Polygon and compares it with the finding as it is now."""
    if not f["tx"]:
        return "none"
    w = open_door()
    record = w.eth.get_transaction(f["tx"])
    root = walk(leaf(*proof.make(f)), f["path"])
    ours = os.environ.get("WALLET_ADDRESS", "").strip().lower()
    right = bytes(record["input"]) == MARK + root and (not ours or record["from"].lower() == ours)
    return "same" if right else "different"


def wake():
    _wake.set()


def start():
    """Locks new findings in the background, a little after they are added."""
    def go():
        pause = 5
        while True:
            _wake.wait(pause)
            _wake.clear()
            time.sleep(8)                                                   # let more findings come in, so they share one record
            try:
                pause = 120 if lock() else 20
            except NoChain as e:
                log.info("Not locked yet: %s", e)
                pause = 300
            except Exception as e:
                log.warning("Not locked yet: %s", type(e).__name__)
                pause = 300
    threading.Thread(target=go, daemon=True, name="kurinji-chain").start()
