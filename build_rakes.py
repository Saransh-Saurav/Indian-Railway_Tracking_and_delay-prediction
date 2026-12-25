"""Find which incoming train's coaches each train uses: python build_rakes.py [download folder]

Nobody publishes these links, so they are worked out from past delays. If train B starts late
exactly on the days when train A arrives late at the same station, B is waiting for A's coaches.
"""
import numpy as np

from build_data import read, read_delays, save
from rakes import late_start

SAME_PATTERN = 0.7  # how closely the two delays must follow each other (1 = perfectly)


def clock(times):
    return times.str[:2].astype(int) * 60 + times.str[3:5].astype(int)


def by_day(delays, ends, first_day, days):
    """{train: its delay at one station on every day of the year, NaN when unknown}"""
    here = delays[delays.station_name.astype(str) == delays.train_no.map(ends).astype(str)]
    table = {}
    for train, rows in here.groupby("train_no", observed=True):
        table[train] = np.full(days, np.nan)
        table[train][(rows.date - first_day).dt.days] = rows.delay.clip(0, 1440)
    return table


def similarity(expected, real):
    """Correlation on the days both are known, or 0 without enough late days to judge."""
    known = ~np.isnan(expected) & ~np.isnan(real)
    expected, real = expected[known], real[known]
    if len(real) < 40 or (real >= 30).sum() < 6 or expected.std() == 0:
        return 0
    return np.corrcoef(expected, real)[0, 1]


def find_links(first, last, starts, arrivals, use):
    """{train: [incoming train, planned minutes between them, days between their start dates]}"""
    links = {}
    ending_at = last.groupby("station_name").groups
    for train, real in starts.items():
        station, leaves = first.at[train, "station_name"], first.at[train, "minute"]
        best = SAME_PATTERN
        for other in ending_at.get(station, []):
            if other == train or other not in arrivals:
                continue
            wait = (leaves - last.at[other, "minute"]) % 1440
            back = last.at[other, "day"] + (last.at[other, "minute"] > leaves)
            for extra in (0, 1):  # the coaches may also stay overnight
                gap, days_back = int(wait + 1440 * extra), int(back + extra)
                if gap < 30:
                    continue
                score = similarity(late_start(shift(arrivals[other], days_back), gap)[use], real[use])
                if score > best:
                    best, links[train] = score, [other, gap, days_back]
    return links


def shift(values, days):
    return np.concatenate([np.full(days, np.nan), values[:len(values) - days]])


def report(links, starts, arrivals, unseen):
    """How well the links would have warned about starts an hour or more late, on days not used to find them."""
    expected = np.concatenate([late_start(shift(arrivals[o], back), gap)[unseen] for o, gap, back in links.values()])
    real = np.concatenate([starts[t][unseen] for t in links])
    known = ~np.isnan(expected) & ~np.isnan(real)
    warned, late = expected[known] >= 60, real[known] >= 60
    print(f"{len(links)} links, tested on {known.sum()} new starts: caught {(warned & late).sum() / late.sum():.0%} "
          f"of starts 60+ min late, and {(warned & late).sum() / warned.sum():.0%} of warnings were right")


def main():
    schedule = read("combined_schedule")
    schedule["number"] = schedule.station_no.astype(int)
    schedule = schedule.sort_values(["train_no", "number"])
    first = schedule[schedule.departure_time != ""].drop_duplicates("train_no").set_index("train_no")
    last = schedule[schedule.arrival_time != ""].drop_duplicates("train_no", keep="last").set_index("train_no")
    first["minute"], last["minute"], last["day"] = clock(first.departure_time), clock(last.arrival_time), last.arrival_day.astype(int) - 1

    delays = read_delays()
    first_day, days = delays.date.min(), (delays.date.max() - delays.date.min()).days + 1
    starts = {t: d for t, d in by_day(delays, first.station_name, first_day, days).items() if (d >= 30).sum() >= 10}
    arrivals = by_day(delays, last.station_name, first_day, days)

    older = np.arange(days) < days * 0.65
    report(find_links(first, last, starts, arrivals, older), starts, arrivals, ~older)
    save("rakes", find_links(first, last, starts, arrivals, np.full(days, True)))


if __name__ == "__main__":
    main()
