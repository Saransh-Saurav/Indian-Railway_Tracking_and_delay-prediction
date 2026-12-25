"""Trip team: AI agents that choose a train for what one passenger needs.

1. The Route agent finds trains. The Listener reads the passenger's own words.
2. The Risk and Comfort agents (ordinary code, no AI) check arrival times, fares and seats.
3. The Planner chooses, and the Critic attacks the choice. The Critic can send the Route agent to look again.
4. The Planner decides, but only among trips that break no rule. The Help agent lists what to do next.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from itertools import pairwise

import requests

from alternatives import alternatives
from delays import STOPS, forecast
from detective import Case, ask, shape
from railmap import TIMETABLE
from search import STATIONS
from sources import connections, fares, railway_notices, seats, trains_on

STATION_NAMES = {s["code"]: s["name"] for s in STATIONS}
REJECTED = "the seat service does not know this train on this route and day"
EXIT_TIME = timedelta(minutes=60)  # from the train to a place in the city
RISKS = ["safe", "no time limit", "unknown", "risky", "too late"]  # best first
CLASSES = {"low price": "SL 2S 3E 3A CC 2A 1A EC", "comfort": "2A 1A EC 3A CC 3E SL 2S"}
USUAL_CLASSES = "3A CC 3E SL 2S 2A EC 1A"
COSTLY = ("Vande Bharat", "Rajdhani", "Shatabdi", "Duronto", "Tejas")  # about ₹2 or more for each km


@dataclass
class Trip:
    legs: list
    chance: int | None = 100  # of catching every connection, or None when not known
    risk: str = "no time limit"
    arrival: str = ""
    late: int = 0
    cost: str = ""  # stays empty when seats could not be checked
    broken: list = field(default_factory=list)  # rules of the passenger that this trip breaks
    warnings: list = field(default_factory=list)

    def __post_init__(self):
        self.leave, self.arrive = self.legs[0]["leave"], self.legs[-1]["arrive"]
        self.minutes = int((self.arrive - self.leave).total_seconds() // 60)
        self.id = "+".join(leg["train"] for leg in self.legs) + f" on {self.leave:%d %b}"

    @property
    def waiting(self):
        return any("waiting list" in w for w in self.warnings)

    def __str__(self):
        route = ", then ".join(f"{leg['name']} from {leg['from_name']} {leg['leave']:%a %d %b %H:%M} to {leg['to_name']} "
                               f"{leg['arrive']:%a %d %b %H:%M}" for leg in self.legs)
        return " ".join([f"{self.id}: {route} ({self.minutes // 60}h {self.minutes % 60}m).", self.arrival, self.cost,
                         *[f"Problem: {p}." for p in self.broken + self.warnings]])


# ---- Route agent ----

def is_night(moment):
    return moment.hour >= 23 or moment.hour < 5


def make_leg(train, start, end, leave, minutes):
    return {"train": train["number"], "name": train["name"], "from": start["code"], "from_name": start["name"],
            "to": end["code"], "to_name": end["name"], "leave": leave, "arrive": leave + timedelta(minutes=minutes),
            "km": train.get("km", 0), "costly": train.get("type", "").startswith(COSTLY)}


def direct(start, end, day):
    return [Trip([make_leg({**t["train"], "km": t.get("distance", 0)}, t["from"], t["to"], datetime.combine(day, time.fromisoformat(t["from"]["departure"])), t["duration"])])
            for t in trains_on(start, end, day.isoformat())["data"]["trains"]]


def nearby(start, end, day):
    pairs = alternatives(STOPS, start, end)
    trips = direct(*max(pairs, key=lambda p: p[2])[:2], day) if pairs else []
    for trip in trips:
        trip.warnings.append(f"this train runs from {trip.legs[0]['from_name']} to {trip.legs[0]['to_name']}, near the stations you asked for")
    return trips


def with_change(start, end, day):
    trips = []
    for found in connections(start, end, day.isoformat()):
        legs = [make_leg(leg["train"], leg["from"], leg["to"], datetime.fromisoformat(f"{leg['from']['date']}T{leg['from']['departure']}"),
                         leg["durationMinutes"]) for leg in found["legs"]]
        chances = [change["connectionProbability"] for change in found["transfers"]]
        trips.append(Trip(legs, None if None in chances else min(chances)))
    return trips


SEARCHES = {"direct trains": direct, "a day earlier": lambda start, end, day: direct(start, end, day - timedelta(days=1)),
            "nearby stations": nearby, "a change of train": with_change}


def timetabled(leg):
    """The run of this train in our timetable, or None."""
    known = leg["from"] in [stop[0] for stop in TIMETABLE.get(leg["train"], [])]
    return Case(leg["train"], leg["from"], leg["leave"].date()) if known else None


def still_possible(trips, skip, now):
    """Leaves out the train to skip and trains that are cancelled or have left, and adds other official notices as warnings."""
    try:
        notices = {(n["train"], n["day"]): n for n in railway_notices()}
        warning = []
    except requests.RequestException:
        notices, warning = {}, ["cancellations could not be checked"]
    kept = []
    for trip in trips:
        runs = [(leg["train"], ((run := timetabled(leg)) and run.start_day or leg["leave"].date()).isoformat()) for leg in trip.legs]
        found = [notices[run] for run in runs if run in notices]
        trip.warnings += warning + [f"{n['train']}: {n['text']}" for n in found]
        if skip not in [leg["train"] for leg in trip.legs] and trip.leave > now and "CANCELLED" not in [n["kind"] for n in found]:
            kept.append(trip)
    return kept


# ---- Risk agent ----

def judge_arrival(trip, need_by):
    last = trip.legs[-1]
    past = forecast(last["train"], last["to"], trip.arrive.date())
    if past:
        trip.late = past["predicted_delay"]
        bad = max(past["bad_day"], trip.late)
        trip.arrival = f"Expected {trip.late} min late, and 1 run in 10 is over {bad} min late."
    else:
        trip.arrival = "Too few past runs to say how late it is."
    if len(trip.legs) > 1:
        trip.arrival += f" The chance of catching the next train is {f'{trip.chance}%' if trip.chance is not None else 'not known'}."
    trip.arrival += "".join(f" It {word} at night ({at:%H:%M})." for word, at in (("leaves", trip.leave), ("arrives", trip.arrive)) if is_night(at))
    for before, after in pairwise(trip.legs):
        off, on = before["arrive"], after["leave"]
        wait = f"wait at {before['to_name']} from {off:%H:%M} to {on:%H:%M} ({int((on - off).total_seconds() // 60) // 60} hours)"
        if is_night(off) or is_night(on) or on.date() > off.date():
            trip.warnings.append(f"night {wait}")
        else:
            trip.arrival += f" Daytime {wait}."
    if not need_by:
        return
    spare = (need_by - trip.arrive).total_seconds() / 60
    if spare < trip.late:
        trip.risk = "too late"
        trip.broken.append("it is expected to arrive after your time limit")
    elif not past:
        trip.risk = "unknown"
    elif spare >= bad and (trip.chance or 0) >= 80:
        trip.risk = "safe"
    else:
        trip.risk = "risky"
        trip.warnings.append("on a bad day it would arrive after your time limit")
    trip.arrival += f" For the time limit: {trip.risk}."


# ---- Comfort agent ----

def wants_cheap(wish, km):
    """Would a costly kind of train be the wrong one to spend a check on?"""
    return wish["priority"] == "low price" or wish["travel_class"] in ("SL", "2S") or 0 < wish["max_fare"] < 2 * km


def judge_cost(trip, wish):
    """Fare and seats of the class that suits the passenger. Uses 2 requests for each train."""
    order = CLASSES.get(wish["priority"], USUAL_CLASSES).split()
    total, parts = 0, []
    try:
        for leg in trip.legs:
            prices = {f["class"]: f["totalFare"] for f in fares(leg["train"], leg["from"], leg["to"])}
            offered = sorted(prices, key=lambda c: order.index(c) if c in order else 99)
            chosen = next((c for c in offered if not wish["max_fare"] or prices[c] <= wish["max_fare"]), offered[0])
            if wish["travel_class"] != "any":
                chosen = wish["travel_class"]  # never swapped for another class
            price = f"₹{prices[chosen]}" if chosen in prices else "fare not known"
            total += prices.get(chosen, 0)
            day = leg["leave"].date()
            days = seats(leg["train"], leg["from"], leg["to"], chosen, day)
            seat = next(s for s in days if s["date"] == day.isoformat())
            free = next((s["date"] for s in days if s["type"] == "AVAILABLE" and s["date"] > seat["date"]), None)
            status = seat["status"]
            if seat["type"] == "WAITLIST":
                status = f"waitlist {status.rsplit('WL', 1)[-1].strip()}"
                trip.warnings.append(f"the {leg['train']} ticket would be on the waiting list ({status})")
            elif seat["type"] not in ("AVAILABLE", "RAC"):
                status = "no booking possible"
                trip.broken.append(f"no {chosen} ticket can be booked on {leg['train']}")
            if free and seat["type"] not in ("AVAILABLE", "RAC"):
                status += f", but seats are free on {datetime.fromisoformat(free):%a %d %b}"
            parts.append(chosen + (f" on {leg['train']}" if len(trip.legs) > 1 else "") + f": {price}, {status}")
    except (requests.RequestException, KeyError, IndexError, StopIteration) as problem:
        status = getattr(getattr(problem, "response", None), "status_code", None)
        if status in (400, 404):
            trip.broken.append(REJECTED)
        else:
            trip.warnings.append("seats and fares could not be checked" + (", as the free seat service is busy. Try again in a minute" if status == 429 else ""))
        return
    trip.cost = "; ".join(parts) + "."
    if wish["max_fare"] and total > wish["max_fare"]:
        trip.broken.append(f"it costs ₹{total}, over your limit of ₹{wish['max_fare']}")


# ---- The AI agents ----

LISTENER = ("You read what an Indian train passenger needs, in any language, and fill in a form. Write only what they said and never guess. "
            "arrive_by is the time they must be at their exam, meeting or other place, as YYYY-MM-DDTHH:MM, or empty if they named no such time. "
            "If they give a time but no day, use the first such time after the earliest arrival. max_fare is in rupees for one person, or 0. "
            "lower_berth is true only for an old, ill, pregnant or disabled passenger, or if they ask for one. "
            "summary is one short, simple English sentence about what they need, spoken to them as 'you'. ")
PLANNER = ("You are the planner of a team that chooses a train for an Indian passenger. Use only the facts you are given, and never invent one. "
           "The time limit matters most, then a seat that can really be had, then what the passenger said is important. "
           "The backup should still work if the first choice fails. "
           "The reason is one or two short, simple sentences to the passenger. It names the trip you choose and the facts of that trip that decided it. ")
CRITIC = ("You are a critic who protects the passenger from a bad plan. Attack the planner's choice, using only the facts. "
          "Look for an arrival close to the time limit, a waiting list, a tight change of train, travel marked as 'at night' that would be hard "
          "for this passenger, and a better trip in the list. If another search could solve a real problem, name it in look_for. "
          "If the plan is good, say so honestly. Write one or two short sentences. ")

WISHES = shape(summary=str, arrive_by=str, priority=["arrive on time", "low price", "short journey", "comfort", "nothing special"],
               travel_class=["1A", "2A", "3A", "3E", "SL", "CC", "EC", "2S", "any"], max_fare=int, lower_berth=bool, avoid_changes=bool)


def listen(words, trips, day, now):
    wish = {"summary": "You named no special needs.", "arrive_by": "", "priority": "nothing special", "travel_class": "any",
            "max_fare": 0, "lower_berth": False, "avoid_changes": False}
    if words:
        earliest = f"The earliest train arrives {min(t.arrive for t in trips):%A %Y-%m-%d %H:%M}. " if trips else ""
        wish = ask(LISTENER, f"Time now: {now:%A %Y-%m-%d %H:%M}. Day of travel: {day:%A %Y-%m-%d}. {earliest}\nThe passenger says: {words}", WISHES)
    limit = re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", wish["arrive_by"])
    wish["need_by"] = datetime.fromisoformat(limit[0]) - EXIT_TIME if limit else None
    return wish


def wish_text(wish):
    limit = f"Be at the station by {wish['need_by']:%a %d %b %H:%M}, 1 hour before." if wish["need_by"] else "No time limit."
    extra = [f"This replaces a train at {wish['near']:%a %d %b %H:%M}, so leaving near that time is best." if wish["near"] else "", f"Class {wish['travel_class']}." if wish["travel_class"] != "any" else "", f"At most ₹{wish['max_fare']}." if wish["max_fare"] else "",
             "Lower berth." if wish["lower_berth"] else "", "No change of train." if wish["avoid_changes"] else "", f"Most important: {wish['priority']}."]
    return " ".join([wish["summary"], limit, *filter(None, extra)])


# ---- Help agent ----

def next_steps(trip, wish):
    steps = [{"text": "Book the ticket on IRCTC", "link": "https://www.irctc.co.in/nget/train-search"}]
    if trip.waiting:
        steps.append({"text": "If the whole ticket is still on the waiting list after charting, IRCTC cancels and refunds it, and you cannot board with it. "
                              "Keep the backup ready. Tatkal booking opens the day before the train starts: 10:00 for AC, 11:00 for sleeper."})
    if wish["lower_berth"]:
        steps.append({"text": "Ask for a lower berth while booking. IRCTC has a separate quota for senior citizens."})
    for leg in trip.legs:
        run, meals = timetabled(leg), {}
        for station, arrive, depart, _ in TIMETABLE[leg["train"]] if run else []:
            if arrive is not None and depart is not None and depart - arrive >= 5 and leg["leave"] < (at := run.time(arrive)) < leg["arrive"]:
                meal = "lunch" if 12 <= at.hour < 15 else "dinner" if 19 <= at.hour < 22 else None
                meals.setdefault(meal, {"text": f"See if IRCTC delivers {meal} to your seat at {STATION_NAMES.get(station, station)}, around {at:%H:%M}",
                                        "link": f"https://www.ecatering.irctc.co.in/station/{station}/outlets"})
        steps += [step for meal, step in meals.items() if meal]
    return steps


def view(trip):
    """A trip as the page shows it."""
    return {"legs": [{**leg, "leave": f"{leg['leave']:%a %d %b, %H:%M}", "arrive": f"{leg['arrive']:%a %d %b, %H:%M}"} for leg in trip.legs],
            "day": trip.leave.date().isoformat(), "arrival": trip.arrival, "cost": trip.cost, "problems": trip.broken + trip.warnings}


# ---- The orchestrator ----

def plan(start, end, day, words, skip, now):
    """Run the team and report every step as it happens."""
    now = now.replace(tzinfo=None)
    trips = still_possible(direct(start, end, day), skip, now)
    yield {"agent": "route", "text": f"Found {len(trips)} direct trains that you can still take on {day:%a %d %b}."}
    wish = listen(words, trips, day, now)
    replaced = timetabled({"train": skip, "from": start, "leave": datetime.combine(day, time())})
    wish["near"] = replaced and replaced.planned
    yield {"agent": "listener", "text": wish_text(wish)}
    board, left = [], [s for s in SEARCHES if s != "direct trains" and not (s == "a day earlier" and day <= now.date())
                       and not (s == "a change of train" and wish["avoid_changes"])]

    def check(found, most):
        """The Risk agent judges every trip, and the Comfort agent the best few (the seat service allows 10 requests a minute)."""
        for trip in found:
            judge_arrival(trip, wish["need_by"])
        # Only a few trains can be checked, so a cheap trip must not lose its place to a fast but costly train
        costly = [t for t in found if any(leg["costly"] and wants_cheap(wish, leg["km"]) for leg in t.legs)]
        found.sort(key=lambda t: (t.risk == "too late" or t in costly, RISKS.index(t.risk), abs(t.leave - wish["near"]).total_seconds() if wish["near"]
                                  else t.late if wish["priority"] == "arrive on time" else t.minutes))
        late = sum(t.risk == "too late" for t in found)
        notes = [f"{late} of {len(found)} would arrive too late."] * bool(late) \
            + [f"Cheaper kinds of train come first. {len(costly)} costly ones, such as Rajdhani, come last."] * bool(costly)
        best, others = found[:most], found[most:]
        while best:
            yield {"agent": "risk", "text": "\n".join([f"{t.id}: {t.arrival}" for t in best] + notes)}
            with ThreadPoolExecutor() as pool:
                list(pool.map(lambda trip: judge_cost(trip, wish), best))
            yield {"agent": "comfort", "text": "\n".join(f"{t.id}: {t.cost or 'could not be checked'}" for t in best)}
            board.extend(best)
            # The next trains replace those the seat service does not know, but only once, because of its limit
            best, others, notes = others[:sum(REJECTED in t.broken for t in best)], [], []

    def look(kind):
        left.remove(kind)
        try:
            found = still_possible(SEARCHES[kind](start, end, day), skip, now)
        except (requests.RequestException, KeyError):
            found = []
        yield {"agent": "route", "text": f"Also looked for {kind}: {len(found)} found."}
        yield from check(found, 1 if trips and kind == "a change of train" else 2)

    yield from check(trips, 3)
    if not board:
        for kind in [s for s in left if s != "a day earlier"]:
            yield from look(kind)
    elif wish["need_by"] and "safe" not in [t.risk for t in board] and "a day earlier" in left:
        yield from look("a day earlier")  # never left to chance
    if not board:
        yield {"error": "No trains were found for this trip. Please try another date or station."}
        return

    def decide(extra=""):
        allowed = {t.id: t for t in [t for t in board if not t.broken] or board}  # the AI cannot choose any other
        # A risky trip cannot come first when a safe one has an equally good seat
        first = [t.id for t in allowed.values() if t.risk not in ("risky", "unknown")
                 or not any(s.risk == "safe" and s.waiting <= t.waiting for s in allowed.values())]
        facts = f"The passenger: {wish_text(wish)}\nTrips:\n" + "\n".join(f"- {t}" for t in board)
        choice = ask(PLANNER, facts + extra, shape(reason=str, choice=first, backup=[*allowed, "none"]))
        return allowed[choice["choice"]], allowed.get(choice["backup"]), choice["reason"], facts

    trip, backup, reason, facts = decide()
    yield {"agent": "planner", "text": f"I would take {trip.id}. {reason}"}
    doubt = ask(CRITIC, f"{facts}\nThe planner chose {trip.id}, with {backup.id if backup else 'no'} backup: {reason}",
                shape(objection=str, accept=bool, look_for=[*left, "nothing"]))
    yield {"agent": "critic", "text": doubt["objection"], "convinced": doubt["accept"]}
    if doubt["look_for"] in left:
        yield from look(doubt["look_for"])
    if not doubt["accept"] or doubt["look_for"] != "nothing":
        trip, backup, reason, _ = decide(f"\nYou first chose {trip.id}. The critic said: {doubt['objection']}\nDecide again. Keep your choice if it is still the best.")
    yield {"agent": "plan", "choice": view(trip), "backup": view(backup) if backup and backup is not trip else None,
           "reason": reason, "next": next_steps(trip, wish)}
