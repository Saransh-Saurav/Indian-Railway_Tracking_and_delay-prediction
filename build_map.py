"""Build data/map_stations.json: python build_map.py [download folder]. Run build_data.py first."""
import json
import math
from collections import Counter
from io import StringIO

import pandas as pd
import requests

from build_data import CODE_ALIASES, read, save

# Every station code with coordinates on Wikidata (public domain, CC0)
QUERY = "SELECT ?code ?coord WHERE { ?s wdt:P5696 ?code; wdt:P625 ?coord. }"
OLD_CODES = {"KLBG": "GR", "BNRS": "MUV", "TVCN": "KCVL"}


def download_places():
    """{code: (lat, lng)}"""
    reply = requests.get("https://query.wikidata.org/sparql", {"query": QUERY}, timeout=60,
                         headers={"Accept": "text/csv", "User-Agent": "railway-map-build/1.0"})
    reply.raise_for_status()
    table = pd.read_csv(StringIO(reply.text), keep_default_na=False)
    points = table.coord.str.extract(r"Point\((\S+) (\S+)\)").astype(float)
    return dict(zip(table.code.str.strip().str.upper(), zip(points[1], points[0])))


def km(a, b):
    """Straight-line distance between two (lat, lng) points."""
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def misplaced(routes, places):
    """Stations that are usually further from the next stop than the railway line is long."""
    bad, total = Counter(), Counter()
    for route in routes:
        for (a, km_a), (b, km_b) in zip(route, route[1:]):
            if a in places and b in places:
                total.update((a, b))
                if km(places[a], places[b]) > (km_b - km_a) * 1.2 + 5:
                    bad.update((a, b))
    return {c for c in bad if bad[c] > 0.6 * total[c]}


def estimate(routes, places):
    """Place unknown stations on the line between the closest known stops on either side."""
    best = {}  # {code: (gap in km, position)}
    for route in routes:
        known = [i for i, (code, _) in enumerate(route) if code in places]
        for left, right in zip(known, known[1:]):
            (a, start), (b, end) = route[left], route[right]
            for code, distance in route[left + 1:right]:
                gap = end - start
                if gap > 0 and gap < best.get(code, (math.inf,))[0]:
                    share = (distance - start) / gap
                    best[code] = gap, tuple(p + (q - p) * share for p, q in zip(places[a], places[b]))
    return {code: position for code, (_, position) in best.items()}


def main():
    with open("data/stations.json", encoding="utf-8") as f:
        stations = json.load(f)
    schedule = read("combined_schedule")
    schedule["distance"] = pd.to_numeric(schedule.distance_from_origin, errors="coerce").fillna(0)
    routes = [list(zip(t.station_name, t.distance)) for _, t in schedule.groupby("train_no", sort=False)]

    found = download_places()
    codes = {s["code"] for s in stations}
    places = {c: found[c] for c in codes if c in found}
    for code in codes - set(places):  # renamed stations may still have their old code on Wikidata
        old = [OLD_CODES.get(code)] + CODE_ALIASES.get(code, "").split()
        places.update({code: found[c] for c in old if c in found and c not in codes})
    for code in misplaced(routes, places):
        del places[code]
    guessed = estimate(routes, places)

    # [code, name, longitude, latitude, trains, 1 if the position is estimated]
    save("map_stations", [
        [s["code"], s["name"], *(round(v, 5) for v in reversed(position)), s["trains"], int(s["code"] in guessed)]
        for s in stations if (position := places.get(s["code"]) or guessed.get(s["code"]))
    ])
    print("estimated:", len(guessed))


if __name__ == "__main__":
    main()
