"""Suggest other stations in the same cities, using the saved timetable (no API requests)."""
from collections import Counter

# Stations serving one city, main ones first
CITY_GROUPS = [g.split() for g in (
    "NDLS NZM ANVT DLI DEE DEC DSA SZM SSB",        # Delhi
    "CSMT MMCT LTT BDTS DR DDR BVI TNA KYN PNVL BSR",  # Mumbai
    "HWH SDAH KOAA SHM SRC",                        # Kolkata
    "MAS MS TBM PER",                               # Chennai
    "SBC SMVB YPR BNC KJM",                         # Bengaluru
    "SC HYB KCG CHZ LPI",                           # Hyderabad
    "PNBE RJPB PPTA DNR PNC",                       # Patna
    "BSB BNRS BCY DDU",                             # Varanasi
    "PRYJ PCOI PRRB PYGS",                          # Prayagraj
    "LKO LJN", "CNB CPA GOY", "AGC AF", "ADI SBIB", "BPL RKMP", "JP GADJ DPA",
    "ERS ERN", "TVC TVCN", "RNC HTE", "GHY KYQ", "ST UDN", "AY AYC",
)]


def _nearby(code):
    """The chosen station first, then the rest of its city."""
    group = next((g for g in CITY_GROUPS if code in g), [])
    return [code] + [c for c in group if c != code]


def alternatives(schedule, start, end):
    """Return [(from, to, number of trains)] for other station pairs in the same two cities."""
    starts, ends = _nearby(start), _nearby(end)
    best, count = set(), Counter()
    for stops in schedule.values():
        pairs = [(a, b) for a in starts for b in ends
                 if a in stops and b in stops and stops[a]["station_no"] < stops[b]["station_no"]]
        count.update(pairs)
        best.update(pairs[:1])  # list each train under its most useful pair only
    best.discard((start, end))
    return [(a, b, count[a, b]) for a, b in sorted(best, key=lambda p: (starts.index(p[0]), -count[p]))]
