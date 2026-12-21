"""Puts your findings, the library files and your keys into one private file for the online computer. Used by website.bat.

The file contains your secret keys. Upload it only to your own Google Cloud Shell, and delete it afterwards.
"""
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
DATA = HERE / "data"


def main():
    out = Path.home() / "Downloads"
    out = (out if out.exists() else BASE) / "kurinji-private.zip"
    if not (BASE / ".env").exists() or not (DATA / "kurinji.db").exists():
        sys.exit("  The .env file or the findings were not found. Start Kurinji once with start.bat first.")
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        copy = Path(folder) / "kurinji.db"
        a, b = sqlite3.connect(DATA / "kurinji.db"), sqlite3.connect(copy)
        a.backup(b)
        b.execute("DELETE FROM sessions")
        b.execute("DELETE FROM settings WHERE key='sound_colours'")      # sound pictures are drawn again there, which saves a big upload
        b.execute("DROP TABLE IF EXISTS cloud")
        b.commit()
        rows = b.execute("SELECT photo, sound, spectro FROM findings").fetchall()
        b.execute("VACUUM")
        a.close()
        b.close()
        z.write(copy, "Solution/data/kurinji.db", zipfile.ZIP_DEFLATED)
        z.write(BASE / ".env", ".env", zipfile.ZIP_DEFLATED)
        for name in ("demo_login.json", "library.npz"):
            if (DATA / name).exists():
                z.write(DATA / name, f"Solution/data/{name}")
        files = sorted({name for row in rows for name in row[:2] if name and (DATA / "files" / name).exists()})
        for name in files:
            z.write(DATA / "files" / name, f"Solution/data/files/{name}")
        for pdf in sorted((BASE / "RAG" / "pdfs").glob("*.pdf")):
            z.write(pdf, f"RAG/pdfs/{pdf.name}")
    print(f"       {len(rows)} findings and {len(files)} files. Made: {out}  ({out.stat().st_size / 1e6:.0f} MB)")


main()
