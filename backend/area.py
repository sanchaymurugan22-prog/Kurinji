"""The name of the area that people and the chat may see.

Some files come with an exact spot as their place, like the map code RP5R+Q6, a house number or "my house".
That could lead someone to a rare animal or to a person's home. Such names are never shown.
"""
import math
import re

from .config import PLACES

EXACT = re.compile(r"\d|\+|\b(my|house|home|residence|flat|apartment|villa)\b", re.I)


def km(lat1, lon1, lat2, lon2):
    a = math.radians(lat2 - lat1)
    b = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return 6371 * math.hypot(a, b)


def area(f):
    """The saved place if it is a normal name. If not, the nearest known area within 25 km, or None."""
    place = (f["place"] or "").strip()
    if place and not EXACT.search(place):
        return place
    if f["lat"] is not None and f["lon"] is not None:
        far, name = min((km(f["lat"], f["lon"], *at), name) for name, at in PLACES.items())
        if far <= 25:
            return name
    return None
