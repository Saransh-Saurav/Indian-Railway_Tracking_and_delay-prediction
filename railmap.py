"""Train routes for the map, from the files made by build_map.py."""
import json
from pathlib import Path


def _load(name):
    return json.loads((Path(__file__).parent / "data" / f"{name}.json").read_text(encoding="utf-8"))


PLACES = {code: (lng, lat) for code, _, lng, lat, *_ in _load("map_stations")}
PATHS = _load("paths")  # {"A B": stations passed between two stops}
TIMETABLE = _load("timetable")  # {train: [[station, arrival, departure, km]]}, times in minutes from day 1


def route_line(codes):
    """Points along the railway through these stops, including stations passed without stopping."""
    line = []
    codes = [c for c in codes if c in PLACES]
    for a, b in zip(codes, codes[1:]):
        between = PATHS.get(f"{min(a, b)} {max(a, b)}", [])
        line += [PLACES[c] for c in (a, *(between if a < b else between[::-1]))]
    return line + [PLACES[c] for c in codes[-1:]]


def trains_at(code):
    """[(train, time)] for every train that stops here, in order of time of day."""
    found = [(train, stop[2] if stop[2] is not None else stop[1])
             for train, stops in TIMETABLE.items() for stop in stops if stop[0] == code]
    return sorted(found, key=lambda t: (t[1] or 0) % 1440)
