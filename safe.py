"""Looks at every file that is about to go to GitHub, and stops if a secret is inside. Used by github.bat."""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = re.compile(r"(^|/)(\.env|Keys/|demo_login\.json)|^data/|firebase-adminsdk|\.db$", re.I)       # data/ is our private database; bonus/data is the open hackathon data
SIGNS = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*[A-Za-z0-9+/]|AIza[0-9A-Za-z_-]{35}|gh[pousr]_[A-Za-z0-9]{30,}|\"private_key\"\s*:\s*\"-----")


def secrets():
    """The values in our own .env file. They are only compared, never shown."""
    env = HERE.parent / ".env"
    for line in env.read_text(encoding="utf-8", errors="ignore").splitlines() if env.exists() else []:
        key, _, value = line.partition("=")
        value = value.strip().strip("\"'")
        if len(value) >= 12 and not key.strip().startswith("#") and "ADDRESS" not in key.upper() and "://" not in value:
            yield value.encode()


def main():
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=d", "-z"], cwd=HERE, capture_output=True, check=True).stdout
    files, words, bad = [f for f in out.decode().split("\0") if f], list(secrets()), []
    for name in files:
        body = (HERE / name).read_bytes()
        if NAMES.search(name) or SIGNS.search(body) or any(w in body for w in words):
            bad.append(f"{name}: has something private inside")
        elif len(body) > 50_000_000:
            bad.append(f"{name}: is bigger than 50 MB")
    if bad:
        subprocess.run(["git", "reset", "-q"], cwd=HERE)
        print("STOPPED. Nothing was sent to GitHub.\n  " + "\n  ".join(bad))
        sys.exit(1)
    print(f"Checked {len(files)} files. No passwords or keys inside.")


main()
