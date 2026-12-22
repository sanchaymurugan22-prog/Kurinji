"""Where things are kept, and the settings read from the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

SOLUTION = Path(__file__).resolve().parent.parent      # ...\Ooty Hacks\Solution
PROJECT = SOLUTION.parent                              # ...\Ooty Hacks
FRONTEND = SOLUTION / "frontend"
DATA = Path(os.environ.get("KURINJI_DATA", SOLUTION / "data"))
FILES = DATA / "files"
DB_FILE = DATA / "kurinji.db"

load_dotenv(PROJECT / ".env")

# Which language model writes first: adaption, gemini or offline. An admin can change it on the Data and model screen.
WRITER = os.environ.get("KURINJI_WRITER", "gemini").strip().lower()

# Demo mode fills in the login screen for the judges. Set KURINJI_DEMO=0 in .env to turn it off.
DEMO = os.environ.get("KURINJI_DEMO", "1") != "0"
DEMO_FILE = FRONTEND / "demo.json"                  # public demo logins, also shown on the website's login screen


def demo_logins():
    """The public demo logins, or none when demo mode is off."""
    import json
    if not DEMO or not DEMO_FILE.exists():
        return []
    return json.loads(DEMO_FILE.read_text(encoding="utf-8")).get("logins", [])


def demo_uids():
    return {d["uid"] for d in demo_logins()}
MAX_FILE = 60 * 1024 * 1024        # one photo or sound
MAX_IMPORT = 2000                  # files in one dataset

PLACES = {                          # name: (latitude, longitude)
    "Mudumalai": (11.565, 76.545), "Masinagudi": (11.570, 76.642), "Ooty": (11.412, 76.695),
    "Coonoor": (11.353, 76.795), "Kotagiri": (11.420, 76.862), "Avalanche": (11.305, 76.590),
    "Mukurthi": (11.385, 76.520),
}
HABITATS = ["Stream", "Shola forest", "Grassland", "Tea estate"]
MAP_BOX = (76.36, 11.21, 76.99, 11.655)   # west, south, east, north of the map picture

for folder in (DATA, FILES):
    folder.mkdir(parents=True, exist_ok=True)
