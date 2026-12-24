"""Train routes and estimated positions for the map, from the files made by build_map.py."""
import json
import math
from bisect import bisect_right
from functools import lru_cache
from itertools import accumulate, pairwise
from pathlib import Path

from delays import STOPS


def _load(name):
    return json.loads((Path(__file__).parent / "data" / f"{name}.json").read_text(encoding="utf-8"))


PLACES = {code: (lng, lat) for code, _, lng, lat, *_ in _load("map_stations")}
PATHS = _load("paths")  # {"A B": stations passed between two stops}
TIMETABLE = _load("timetable")  # {train: [[station, arrival, departure, km]]}, times in minutes from day 1

RUNNING = _load("running")  # {train: [type, weekdays it starts on]}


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


def expected_times(train):
    """[(station, arrival, departure)] with this train's usual delay at each stop added to the timetable."""
    times, latest = [], 0
    for code, arrive, depart, _ in TIMETABLE[train]:
        if code not in PLACES:
            continue
        delay = (STOPS[train].get(code, [])[1:2] or [0])[0]
        latest = arrive = max(latest, (depart if arrive is None else arrive) + delay)  # never goes back in time
        latest = depart = max(latest, (arrive if depart is None else depart + delay))
        times.append((code, arrive, depart))
    return times


EXPECTED = {train: times for train in RUNNING if len(times := expected_times(train)) > 1}


@lru_cache(maxsize=None)
def leg(a, b):
    """The line between two stops, with the distance covered at each of its points."""
    line = route_line([a, b])
    # A degree of longitude gets shorter away from the equator, hence the cosine
    steps = [math.hypot((q[0] - p[0]) * math.cos(math.radians(p[1])), q[1] - p[1]) for p, q in pairwise(line)]
    return line, list(accumulate(steps, initial=0))


def position(times, minute):
    """Where a train is, so many minutes after midnight of its first day."""
    for (a, _, depart), (b, arrive, _) in pairwise(times):
        if minute <= depart:
            return PLACES[a]
        if minute < arrive:
            line, distances = leg(a, b)
            target = distances[-1] * (minute - depart) / (arrive - depart)
            i = min(bisect_right(distances, target), len(line) - 1)
            step = distances[i] - distances[i - 1]
            share = (target - distances[i - 1]) / step if step else 0
            return tuple(p + (q - p) * share for p, q in zip(line[i - 1], line[i]))
    return PLACES[times[-1][0]]


def trains_now(now):
    """[[train, type, longitude, latitude, and the same a minute later]] for every train on its way."""
    minute = now.hour * 60 + now.minute + now.second / 60
    found = []
    for train, times in EXPECTED.items():
        kind, days = RUNNING[train]
        for days_ago in range(times[-1][1] // 1440 + 1):
            elapsed = minute + days_ago * 1440
            if (now.weekday() - days_ago) % 7 in days and times[0][2] <= elapsed <= times[-1][1]:
                points = position(times, elapsed) + position(times, elapsed + 1)
                found.append([train, kind, *(round(v, 5) for v in points)])
    return found
