"""Guardian: when a watched train is in trouble, it calls the AI team that can help.

The Detective team explains a long delay. The Trip team finds another train.
Plain rules decide when to call them, and each is called at most once for a journey.
"""
import logging
import time
from datetime import datetime, timedelta

import requests

from detective import solve
from railmap import TIMETABLE
from trip import EXIT_TIME, plan

LONG_DELAY, REFUND_DELAY = 30, 180  # minutes
REFUND = {
    True: "Refund: when a train is cancelled, IRCTC returns the full fare of an e-ticket by itself. Do not cancel the ticket.",
    False: "Refund: the train is over 3 hours late at your station, so you can get the full fare back if nobody on the ticket travels. "
           "Claim it on IRCTC before the train leaves.",
}


def misses_limit(alert, case, delay):
    """Would this train now arrive too late for the passenger's time limit?"""
    if not alert["be_there_by"]:
        return False
    arrival = next(stop[1] for stop in TIMETABLE[case.train] if stop[0] == alert["destination"])
    return case.time(arrival + delay) > datetime.fromisoformat(alert["be_there_by"]) - EXIT_TIME


def teams_needed(alert, case, delay, cancelled):
    needed = []
    if delay >= LONG_DELAY and not cancelled:
        needed.append("reason")
    if alert["destination"] and (cancelled or delay >= REFUND_DELAY or misses_limit(alert, case, delay)):
        needed.append("plan")
    return needed


def find_reason(alert, case, now):
    verdict = list(solve(case.train, case.station, case.planned.date(), now))[-1]
    return None if "error" in verdict else f"Why it is late: {verdict['explanation']} {verdict['advice']}"


def find_plan(alert, case, now):
    """Another train on the same day, or else on the next day."""
    time.sleep(60)  # the free seat service allows 10 requests a minute, and the news itself has already been sent
    limit = f"I must be there by {alert['be_there_by']}." if alert["be_there_by"] else ""
    day = max(case.planned, now).date()
    for start in (day, day + timedelta(days=1)):
        last = list(plan(case.station, alert["destination"], start, limit, case.train, now))[-1]
        if "error" not in last:
            break
    else:
        return "Another train: none was found for that day or the next."
    trip = last["choice"]
    legs = "\n".join(f"  {leg['train']} {leg['name']}: {leg['from_name']} {leg['leave']} to {leg['to_name']} {leg['arrive']}" for leg in trip["legs"])
    return "\n".join(filter(None, [f"Another train:\n{legs}", f"  {trip['arrival']}", trip["cost"] and f"  {trip['cost']}",
                                   *[f"  Problem: {p}." for p in trip["problems"]], f"  {last['reason']}"]))


TEAMS = {"reason": find_reason, "plan": find_plan}


def advise(alert, case, delay, cancelled, already, now):
    """{kind: text} from every team that is needed and was not called before."""
    advice = {}
    for kind in teams_needed(alert, case, delay, cancelled):
        try:
            text = kind not in already and TEAMS[kind](alert, case, now)
        except (requests.RequestException, LookupError, TypeError, ValueError) as problem:
            logging.warning("The %s team could not help with alert %s: %r", kind, alert["id"], problem)
            continue
        if text:
            advice[kind] = text
    if (cancelled or delay >= REFUND_DELAY) and "refund" not in already:
        advice["refund"] = REFUND[cancelled]
    return advice
