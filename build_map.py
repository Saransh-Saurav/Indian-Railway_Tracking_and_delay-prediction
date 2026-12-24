"""Build the map files in data/: python build_map.py [download folder]. Run build_data.py first."""
import heapq
import json
import math
from collections import Counter, defaultdict
from io import StringIO
from statistics import median

import pandas as pd
import requests

from build_data import CODE_ALIASES, read, read_delays, save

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


def find_path(network, start, end, limit):
    """Shortest way through the network (Dijkstra's algorithm), or None if it is longer than `limit` km."""
    queue, done = [(0, start, (start,))], set()
    while queue:
        distance, code, path = heapq.heappop(queue)
        if code == end:
            return path
        if code not in done:
            done.add(code)
            for neighbour, length in network[code].items():
                if neighbour not in done and distance + length <= limit:
                    heapq.heappush(queue, (distance + length, neighbour, (*path, neighbour)))
    return None


def build_network(routes):
    """Split long hops of fast trains into the small steps of slow trains.

    Going from the shortest hop to the longest: if the smaller steps already connect two stations over about
    the same distance, the hop is that path. If not, it is a new piece of line.
    """
    hops = defaultdict(list)
    for route in routes:
        for (a, km_a), (b, km_b) in zip(route, route[1:]):
            if km_b > km_a and a != b:
                hops[min(a, b), max(a, b)].append(km_b - km_a)
    network, paths = defaultdict(dict), {}
    for (a, b), lengths in sorted(hops.items(), key=lambda h: median(h[1])):
        length = median(lengths)
        path = find_path(network, a, b, length * 1.05 + 1)
        if path:
            paths[f"{a} {b}"] = path[1:-1]
        else:
            network[a][b] = network[b][a] = length
    return network, paths


def running_days(delays):
    """{train: weekdays it starts on (Monday is 0)}, taken from the dates of its past runs."""
    runs = delays[["train_no", "date"]].drop_duplicates()
    counts = runs.groupby(["train_no", runs.date.dt.dayofweek], observed=True).size().unstack(fill_value=0)
    often = counts.ge(counts.max(axis=1) / 2, axis=0)  # ignores a rare extra run
    return {train: [day for day in range(7) if often.at[train, day]] for train in often.index}


def minutes(day, time):
    """Minutes since midnight of the train's first day, or None."""
    if not time:
        return None
    hour, minute = time.split(":")[:2]
    return (int(day) - 1) * 1440 + int(hour) * 60 + int(minute)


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

    places.update(guessed)
    network, paths = build_network([[s for s in route if s[0] in places] for route in routes])
    save("map_network", [
        [[round(v, 4) for v in reversed(places[c])] for c in (a, b)] for a in network for b in network[a] if a < b
    ])
    save("paths", paths)
    # {train: [[station, arrival, departure, km from the start]]}
    timetable = defaultdict(list)
    for s in schedule.itertuples():
        timetable[s.train_no].append([s.station_name, minutes(s.arrival_day, s.arrival_time),
                                      minutes(s.departure_day, s.departure_time), round(s.distance)])
    save("timetable", timetable)

    types = read("train_details").drop_duplicates("train_no").set_index("train_no").type_code.str.removesuffix("-TRAINS")
    days = running_days(read_delays())
    save("running", {t: [types.get(t, "EXP"), days[t]] for t in timetable if t in days})


if __name__ == "__main__":
    main()
