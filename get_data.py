"""Gets real photos and sounds of Nilgiri animals from iNaturalist, with place and time, and adds them to Kurinji.

Only open licences are used, and the name of each photographer is kept with the finding.
get_data.bat   the first set, used to set the rules
fresh.bat      a second set with other files and other animals, used only for the model test
"""
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from backend import dataset, db, seed  # noqa: E402
from backend.config import PROJECT  # noqa: E402

FRESH = "fresh" in sys.argv
FIRST = PROJECT / "ML" / "nilgiri"
OUT = PROJECT / "ML" / "nilgiri_fresh" if FRESH else FIRST
WHO = {"User-Agent": "Kurinji-OotyHacks2026/1.0 (student project)"}
LICENCE = "cc0,cc-by,cc-by-nc,cc-by-sa,cc-by-nc-sa"
NEAR = {"swlat": 10.8, "swlng": 76.0, "nelat": 12.2, "nelng": 77.6}          # the Nilgiris and the forests around them
WIDER = {"swlat": 8.0, "swlng": 74.0, "nelat": 15.5, "nelng": 78.5}          # the southern Western Ghats
PHOTOS = {"Elephas maximus": 6, "Bos gaurus": 6, "Panthera pardus": 5, "Panthera tigris": 5, "Axis axis": 6, "Rusa unicolor": 6, "Muntiacus": 4, "Cuon alpinus": 5,
          "Melursus ursinus": 5, "Sus scrofa": 4, "Macaca radiata": 5, "Macaca silenus": 6, "Semnopithecus johnii": 6, "Semnopithecus priam": 4, "Nilgiritragus hylocrius": 6,
          "Ratufa indica": 5, "Pavo cristatus": 4, "Gallus sonneratii": 5, "Martes gwatkinsii": 4, "Urva vitticolla": 4, "Montecincla cachinnans": 5, "Sholicola major": 5,
          "Salea horsfieldii": 5, "Calotes": 4, "Raorchestes": 6}
SOUNDS = {"Eudynamys scolopaceus": 4, "Pycnonotus jocosus": 5, "Myophonus horsfieldii": 6, "Gallus sonneratii": 5, "Pavo cristatus": 3, "Montecincla cachinnans": 5,
          "Sholicola major": 4, "Ocyceros griseus": 5, "Spilornis cheela": 4, "Ninox scutulata": 4, "Otus bakkamoena": 3, "Psilopogon viridis": 4, "Ratufa indica": 3,
          "Semnopithecus johnii": 4, "Muntiacus": 2, "Raorchestes": 14}

if FRESH:
    PHOTOS = {n: 2 for n in ("Elephas maximus", "Bos gaurus", "Panthera pardus", "Panthera tigris", "Axis axis", "Rusa unicolor", "Muntiacus", "Cuon alpinus", "Melursus ursinus",
                             "Macaca radiata", "Macaca silenus", "Semnopithecus johnii", "Semnopithecus priam", "Nilgiritragus hylocrius", "Ratufa indica", "Pavo cristatus", "Gallus sonneratii",
                             "Canis aureus", "Felis chaus", "Hystrix indica", "Lepus nigricollis", "Paradoxurus hermaphroditus", "Antilope cervicapra", "Funambulus", "Montecincla cachinnans",
                             "Salea horsfieldii", "Raorchestes", "Psammophilus", "Draco dussumieri")}
    SOUNDS = {n: 2 for n in ("Eudynamys scolopaceus", "Pycnonotus jocosus", "Myophonus horsfieldii", "Gallus sonneratii", "Pavo cristatus", "Ocyceros griseus", "Spilornis cheela",
                             "Ninox scutulata", "Psilopogon viridis", "Pycnonotus cafer", "Copsychus saularis", "Centropus sinensis", "Dicrurus paradiseus", "Orthotomus sutorius",
                             "Vanellus indicus", "Glaucidium radiatum", "Axis axis")} | {"Raorchestes": 5, "Nyctibatrachus": 3, "Indosylvirana": 3}


def get(url, limit=8_000_000):
    """Downloads one thing, and tries again after a short wait."""
    for wait in (2, 6, 15):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=WHO), timeout=30) as r:
                body = r.read(limit + 1)
            return body if len(body) <= limit else None
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            time.sleep(wait)
        except OSError:
            time.sleep(wait)
    return None


def find(name, kind, box, count):
    ask = {"taxon_name": name, "quality_grade": "research", kind: "true", f"{kind[:-1]}_license": LICENCE, "order_by": "votes" if kind == "photos" else "created_at", "per_page": count, **box}
    body = get("https://api.inaturalist.org/v1/observations?" + urllib.parse.urlencode(ask))
    time.sleep(1.1)                                              # iNaturalist asks for about one question per second
    return json.loads(body)["results"] if body else []


def collect():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    used = {int(p.stem.split("_")[1]) for p in FIRST.glob("*_*.*") if p.stem.split("_")[1].isdigit()} if FRESH else set()       # never the same file twice
    with ThreadPoolExecutor(6) as helpers:
        for kind, wanted in (("photos", PHOTOS), ("sounds", SOUNDS)):
            for name, need in wanted.items():
                got, people = 0, {}
                for box in (NEAR, WIDER):
                    picks = []
                    for o in find(name, kind, box, need * 4 + (20 if FRESH else 0)) if got < need else []:
                        if len(picks) >= (need - got) + 2 or o["id"] in used or not o.get("taxon") or len(o["taxon"]["name"].split()) < 2:
                            continue
                        person = (o.get("user") or {}).get("login")
                        if people.get(person, 0) >= 2:           # not too many from one person, so the test is fair
                            continue
                        thing = (o.get(kind) or [{}])[0]
                        url = (thing.get("url") or "").replace("/square.", "/large.") if kind == "photos" else thing.get("file_url") or ""
                        end = Path(urllib.parse.urlparse(url).path).suffix.lower()
                        if not thing.get("license_code") or end not in (".jpg", ".jpeg", ".png", ".wav", ".mp3", ".m4a", ".ogg", ".flac"):
                            continue
                        used.add(o["id"])
                        people[person] = people.get(person, 0) + 1
                        picks.append((o, thing, person, end, helpers.submit(get, url)))
                    for o, thing, person, end, file_wait in picks:
                        body = file_wait.result()
                        if not body or got >= need:
                            continue
                        file = f"{kind[:-1]}_{o['id']}{end}"
                        (OUT / file).write_bytes(body)
                        lon, lat = (o.get("geojson") or {}).get("coordinates") or ("", "")
                        rows.append({"file": file, "species": " ".join(o["taxon"]["name"].split()[:2]), "place": (o.get("place_guess") or "").split(",")[0][:60], "lat": lat, "lon": lon,
                                     "time": (o.get("time_observed_at") or o.get("observed_on") or "")[:16],
                                     "credit": f"{thing.get('attribution') or person}, iNaturalist {o['id']}"})
                        got += 1
                print(f"   {kind[:-1]}  {name:26s} {got} of {need}", flush=True)
    box = PROJECT / "ML" / "train" / "noise_test.zip"
    if FRESH and box.exists():                                   # real rain, wind and machines that our model did not learn from
        with zipfile.ZipFile(box) as z:
            for n in z.namelist():
                if n.endswith(".flac"):
                    (OUT / n).write_bytes(z.read(n))
                    rows.append({"file": n, "species": "noise", "place": "", "lat": "", "lon": "", "time": "", "credit": "ESC-50, Karol J. Piczak, CC BY-NC"})
    with open(OUT / "details.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["file", "species", "place", "lat", "lon", "time", "credit"])
        w.writeheader()
        w.writerows(rows)
    return rows


def main():
    print("Getting real photos and sounds from iNaturalist. This takes 10 to 20 minutes.\n", flush=True)
    rows = collect()
    if len(rows) < 20:
        raise SystemExit("\nToo few files arrived. Check the internet and start this again.")
    print(f"\n{len(rows)} files arrived. Adding them to Kurinji ...", flush=True)
    db.start()
    seed.start()
    uploads = [("details.csv", (OUT / "details.csv").read_bytes())] + [(r["file"], (OUT / r["file"]).read_bytes()) for r in rows]
    with db.connect() as con:
        admin = con.execute("SELECT id FROM users WHERE role='admin' ORDER BY id LIMIT 1").fetchone()[0]
    done = dataset.add(uploads, admin, "test" if FRESH else "dataset")
    print(f"Added {done['added']}, copies {done['copy']}, broken {done['broken']}, without place or time {done['missing']}.")
    print("\nNow open start.bat. Kurinji checks all of them in about 5 minutes.")


if __name__ == "__main__":
    main()
