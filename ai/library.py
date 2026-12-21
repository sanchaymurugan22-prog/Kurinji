"""The library: finds the right page before the chat answers (this is RAG).

It reads the PDFs in RAG/pdfs and the animal notes. Each piece of text gets a meaning code, so a question
in Tamil finds a page in English. A normal word search runs beside it, and the two lists are joined.
"""
import logging
import re
import threading

import numpy as np

from backend.config import DATA, PROJECT

from . import species

log = logging.getLogger("kurinji")
PDFS = PROJECT / "RAG" / "pdfs"
SAVED = DATA / "library.npz"
MODEL = "intfloat/multilingual-e5-small"
ABOUT = [
    ("How Kurinji decides", "Kurinji gives one of four answers. Known: the name is strong enough. Maybe new: it is clearly an animal, but no known name fits. "
     "Not sure: the clue is too poor, or the clues do not agree. Noise: only rain, wind, people, machines or an empty photo. Kurinji never forces a name."),
    ("How Kurinji uses clues", "Photos are read by MegaDetector and SpeciesNet. Sounds are read by BirdNET. Place and time are checked with BirdNET's list of animals for each "
     "place and week, and with notes about Nilgiri animals. The clues are joined. A missing clue is left out."),
    ("How unknown groups are made", "Every photo and sound gets a code from the models. Findings with close codes are put in one group without using any names. Kurinji also checks "
     "if only the rain or the recorder is alike. When a scientist names one finding, Kurinji looks at similar ones again."),
    ("What to check first", "Findings are ordered by how clear they are, how often they come, and how unusual they are. Scientists can keep one as unknown, give it a name, or say it is noise."),
    ("How records are protected", "Each finding gets two fingerprints, SHA-256 and SHA3-256. Only a short code made from them is saved on the Polygon blockchain (Amoy test network). "
     "Photos, sounds and places stay private. If anything is changed later, the code no longer matches. Officers do not see the exact place of rare animals."),
]
_ready = {"items": None}
_lock = threading.Lock()


def pieces(text, size=900, again=150):
    """Cuts long text into parts that overlap a little, at the end of a sentence when possible."""
    text = re.sub(r"\s+", " ", text).strip()
    at = 0
    while at < len(text):
        end = min(at + size, len(text))
        if end < len(text):
            stop = text.rfind(". ", at + size // 2, end)
            end = stop + 1 if stop > 0 else end
        if end - at > 60:
            yield text[at:end].strip()
        if end >= len(text):
            return
        at = max(end - again, at + 1)


def read_all():
    """Every piece of text, with the name of the place it came from."""
    items = [{"title": title, "where": "About Kurinji", "text": f"{title}. {text}"} for title, text in ABOUT]
    items += [{"title": name, "where": "Animal notes", "text": text} for name, text in species.notes()]
    from pypdf import PdfReader
    for pdf in sorted(PDFS.glob("*.pdf")) if PDFS.exists() else []:
        title = pdf.stem.replace("_", " ").capitalize()
        try:
            for n, page in enumerate(PdfReader(pdf).pages, 1):
                text = (page.extract_text() or "").encode("utf-8", "ignore").decode()
                items += [{"title": title, "where": f"Page {n}", "text": p} for p in pieces(text)]
        except Exception as e:
            log.warning("%s could not be read: %s", pdf.name, e)
    return items


def _mark():
    files = [(p.name, p.stat().st_size) for p in sorted(PDFS.glob("*.pdf"))] if PDFS.exists() else []
    return repr((MODEL, files, ABOUT, species.TABLE))


def _model():
    if "model" not in _ready:
        from sentence_transformers import SentenceTransformer
        try:
            _ready["model"] = SentenceTransformer(MODEL, device="cpu", local_files_only=True)
        except Exception:
            _ready["model"] = SentenceTransformer(MODEL, device="cpu")
    return _ready["model"]


def words(text):
    return re.findall(r"\w{2,}", text.lower())


def open_library():
    """Reads everything the first time (one or two minutes), and opens the saved copy after that."""
    with _lock:
        if _ready["items"]:
            return
        items = codes = None
        if SAVED.exists():
            with np.load(SAVED) as saved:
                if str(saved["mark"]) == _mark():
                    items = [dict(zip(("title", "where", "text"), row)) for row in saved["items"].tolist()]
                    codes = saved["codes"]
        if items is None:
            items = read_all()
            try:
                codes = _model().encode([f"passage: {i['text']}" for i in items], normalize_embeddings=True, batch_size=32).astype(np.float32)
                np.savez_compressed(SAVED, mark=_mark(), items=np.array([[i["title"], i["where"], i["text"]] for i in items]), codes=codes)
            except Exception as e:
                log.warning("The meaning search is off, only the word search works: %s", e)
        from rank_bm25 import BM25Okapi
        _ready.update(codes=codes, index=BM25Okapi([words(i["text"]) or ["-"] for i in items]), items=items)
        log.info("The library is ready: %d pieces of text", len(items))


def search(question, n=5):
    """The best pieces for a question."""
    open_library()
    items, score = _ready["items"], {}
    by_word = _ready["index"].get_scores(words(question))
    for place, i in enumerate(np.argsort(-by_word)[:20]):
        if by_word[i] > 0:
            score[int(i)] = 1 / (30 + place)
    if _ready["codes"] is not None:
        try:
            q = _model().encode([f"query: {question}"], normalize_embeddings=True)[0]
            near = _ready["codes"] @ q
            for place, i in enumerate(np.argsort(-near)[:20]):
                score[int(i)] = score.get(int(i), 0) + 1.4 / (30 + place)
        except Exception as e:
            log.warning("The meaning search did not work: %s", e)
    return [items[i] for i in sorted(score, key=score.get, reverse=True)[:n]]


def warm():
    def go():
        try:
            open_library()
            if _ready["codes"] is not None:
                _model()
        except Exception:
            log.exception("The library could not be opened")
    threading.Thread(target=go, daemon=True, name="kurinji-library").start()
