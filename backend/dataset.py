"""Adds many files at once and cleans them: copies, broken files, missing places, different names for one animal."""
import csv
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from ai.species import ANIMALS

from . import db, media, pipeline, seed
from .config import FILES, HABITATS, MAX_FILE, MAX_IMPORT, PLACES

# Column names that different datasets use for the same thing
COLUMNS = {
    "file": ["file", "filename", "file_name", "filepath", "path", "image", "image_id", "audio", "recording", "media"],
    "label": ["label", "species", "common_name", "scientific_name", "name", "class", "animal", "primary_label"],
    "place": ["place", "location", "site", "locality", "station", "area"],
    "lat": ["lat", "latitude", "decimallatitude"], "lon": ["lon", "lng", "long", "longitude", "decimallongitude"],
    "time": ["time", "datetime", "date", "timestamp", "taken_at", "eventdate", "recorded_at"],
    "habitat": ["habitat", "environment", "landcover", "habitat_type"], "note": ["note", "notes", "credit", "attribution"],
}
# Different names for one animal -> the name Kurinji uses
NAMES = {
    "Asian elephant": ["elephas maximus", "indian elephant", "elephant"], "Gaur": ["bos gaurus", "indian bison", "bison"],
    "Leopard": ["panthera pardus", "indian leopard", "panther"], "Tiger": ["panthera tigris", "bengal tiger"],
    "Spotted deer": ["axis axis", "chital", "axis deer"], "Sambar": ["rusa unicolor", "cervus unicolor", "sambar deer"],
    "Lion-tailed macaque": ["macaca silenus", "wanderoo"], "Bonnet macaque": ["macaca radiata"],
    "Nilgiri langur": ["semnopithecus johnii", "trachypithecus johnii"], "Nilgiri tahr": ["nilgiritragus hylocrius", "hemitragus hylocrius"],
    "Dhole": ["cuon alpinus", "asiatic wild dog", "indian wild dog", "wild dog"], "Sloth bear": ["melursus ursinus"],
    "Wild boar": ["sus scrofa", "wild pig"], "Indian giant squirrel": ["ratufa indica", "malabar giant squirrel"],
    "Malabar whistling thrush": ["myophonus horsfieldii"], "Grey junglefowl": ["gallus sonneratii", "gray junglefowl"],
    "Asian koel": ["eudynamys scolopaceus"], "Red-whiskered bulbul": ["pycnonotus jocosus"],
    "Indian peafowl": ["pavo cristatus", "peacock", "peafowl"],
}
_same = {a["sci"].lower(): a["name"] for a in ANIMALS} | {a["name"].lower(): a["name"] for a in ANIMALS} | {
    other: good for good, others in NAMES.items() for other in [good.lower(), *others]}
_EMPTY = {"", "na", "n/a", "nan", "none", "null", "-", "?"}
_same |= {w: "Unknown animal" for w in ("unknown", "unidentified", "unfamiliar", "novel", "new species", "unknown species", "unknown animal")}
_same |= {w: "Noise" for w in ("noise", "background", "background noise", "environmental noise", "rain", "wind", "silence", "empty", "blank", "no animal")}


def one_name(text):
    """'Panthera_pardus ' -> ('Leopard', True). True means the name was changed."""
    tidy = re.sub(r"[_\s]+", " ", text or "").strip()
    if tidy.lower() in _EMPTY:
        return None, False
    good = _same.get(tidy.lower())
    return (good, good != text) if good else (tidy[:1].upper() + tidy[1:], False)


def one_time(text):
    text = (text or "").strip()
    for shape in (None, "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%d-%m-%Y", "%d/%m/%Y", "%Y:%m:%d %H:%M:%S", "%Y/%m/%d %H:%M"):
        try:
            t = datetime.fromisoformat(text) if shape is None else datetime.strptime(text, shape)
            return t.replace(tzinfo=None).isoformat(timespec="minutes")
        except ValueError:
            continue
    return None


def number(text, low, high):
    try:
        n = float(text)
    except (TypeError, ValueError):
        return None
    return n if low <= n <= high else None


def read_table(data):
    """The dataset's CSV -> {file name: its details}."""
    for code in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(code)
            break
        except UnicodeDecodeError:
            continue
    else:
        return {}
    try:
        kind = csv.Sniffer().sniff(text[:4000], ",;\t|")
    except csv.Error:
        kind = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=kind)
    find = {}
    for ours, theirs in COLUMNS.items():
        for head in reader.fieldnames or []:
            if re.sub(r"[\s-]+", "_", (head or "").strip().lower()) in theirs:
                find.setdefault(ours, head)
    if "file" not in find:
        return {}
    out = {}
    for row in reader:
        details = {ours: (row.get(head) or "").strip() for ours, head in find.items()}
        out[Path(details["file"].replace("\\", "/")).name.lower()] = details
        out.setdefault(Path(details["file"].replace("\\", "/")).stem.lower(), details)
    return out


def unpack(uploads):
    """Gives (name, bytes) for every file, also the ones inside zip files. Returns 'None' bytes when a file is too big."""
    count = 0
    for name, data in uploads:
        if name.lower().endswith(".zip"):
            try:
                box = zipfile.ZipFile(io.BytesIO(data))
            except zipfile.BadZipFile:
                yield name, None
                continue
            for item in box.infolist():
                short = PurePosixPath(item.filename.replace("\\", "/")).name
                if item.is_dir() or not short or short.startswith((".", "__")):
                    continue
                count += 1
                if count > MAX_IMPORT:
                    return
                yield short, None if item.file_size > MAX_FILE else box.read(item)
        else:
            count += 1
            if count > MAX_IMPORT:
                return
            yield name, data


def add(uploads, user_id, source="dataset"):
    tables, files = {}, []
    for name, data in unpack(uploads):
        if name.lower().endswith((".csv", ".tsv")) and data is not None:
            tables.update(read_table(data))
        else:
            files.append((name, data))
    done = {"added": 0, "copy": 0, "name": 0, "missing": 0, "broken": 0, "other": 0}
    new = []
    with db.connect() as con:
        def note(what, detail):
            done[what] += 1
            db.insert(con, "cleaned", what=what, detail=detail, created=db.now())
        for name, data in files:
            end = Path(name).suffix.lower()
            kind = "photo" if end in media.PHOTO else "sound" if end in media.SOUND else None
            if kind is None:
                done["other"] += 1
                continue
            if not data:
                note("broken", name)
                continue
            path = FILES / f"part_{len(new)}{end}"
            path.write_bytes(data)
            code = media.sha(path)
            if con.execute(f"SELECT 1 FROM findings WHERE {kind}_sha=?", (code,)).fetchone():
                path.unlink()
                note("copy", name)
                continue
            try:
                media.read_photo(path) if kind == "photo" else media.read_sound(path)
            except media.BadFile:
                path.unlink()
                note("broken", name)
                continue
            path = path.replace(FILES / f"{code[:24]}{end}")
            info = tables.get(name.lower()) or tables.get(Path(name).stem.lower()) or {}
            label, changed = one_name(info.get("label"))
            if changed:
                note("name", f"{info['label']} = {label}")
            place = info.get("place") if (info.get("place") or "").lower() not in _EMPTY else None
            lat, lon = number(info.get("lat"), -90, 90), number(info.get("lon"), -180, 180)
            if lat is None or lon is None:
                lat, lon = PLACES.get((place or "").title(), (None, None))
            when = one_time(info.get("time"))
            if (not place and lat is None) or not when:
                note("missing", name)
            habitat = next((h for h in HABITATS if h.lower() == (info.get("habitat") or "").lower()), info.get("habitat") or None)
            fid = db.insert(con, "findings", title=name, kind="waiting", place=place, lat=lat, lon=lon, taken_at=when,
                            habitat=habitat, label=label, note=(info.get("note") or "")[:500] or None, source=source, added_by=user_id, created=db.now(),
                            **{kind: path.name, f"{kind}_sha": code})
            seed.seal(con, fid)
            new.append(fid)
            done["added"] += 1
        if done["added"] or done["copy"] or done["broken"]:
            db.alert(con, "db", "Files were cleaned",
                     f"{done['added']} added, {done['copy']} copies removed, {done['broken']} broken files set aside", "data", admin_only=1)
    for fid in new:
        pipeline.add(fid)
    return done
