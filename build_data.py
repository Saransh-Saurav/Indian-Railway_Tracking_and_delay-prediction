"""Build data/stations.json and data/trains.json. Run again only to refresh the data."""
import json
from collections import Counter

import pandas as pd

KAGGLE = "https://www.kaggle.com/api/v1/datasets/download/rxydenxd/indian-railways-delay-dataset"

# Other names people type for a word in an official name
WORD_ALIASES = {
    "BANGALORE": "BENGALURU", "BENGALURU": "BANGALORE", "MYSORE": "MYSURU", "HUBBALLI": "HUBLI",
    "TRIVANDRUM": "THIRUVANANTHAPURAM", "ALLEPPEY": "ALAPPUZHA", "BELLARY": "BALLARI",
    "GURGAON": "GURUGRAM", "BHATINDA": "BATHINDA", "BRAHMAPUR": "BERHAMPUR", "NASIK": "NASHIK",
    "RAJDHNI": "RAJDHANI", "EXP": "EXPRESS", "SPL": "SPECIAL", "SMPRK": "SAMPARK KRANTI",
}
# Old codes and names of renamed stations, plus heavily shortened names
CODE_ALIASES = {
    "DDU": "MGS MUGHAL SARAI", "PRYJ": "ALD ALLAHABAD", "VGLJ": "JHS", "RKMP": "HBJ HABIBGANJ",
    "CSMT": "CSTM CST VT CHHATRAPATI", "MMCT": "BCT", "LTT": "MUMBAI LOKMANYA TILAK",
    "BDTS": "MUMBAI", "NZM": "HAZRAT DELHI", "ANVT": "DELHI", "DLI": "OLD", "KOP": "KOLHAPUR",
    "HWH": "KOLKATA", "SDAH": "KOLKATA",
}


def aliases(code, name):
    name = name.replace("S KRANTI", "SMPRK")
    return " ".join([CODE_ALIASES.get(code, "")] + [WORD_ALIASES.get(w, "") for w in name.split()]).split()


def read(name):
    # keep_default_na=False: otherwise pandas reads a station code like "NA" as an empty value
    return pd.read_csv(f"{KAGGLE}/{name}.csv", dtype=str, keep_default_na=False)


def save(name, rows):
    with open(f"data/{name}.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, separators=(",", ":"))
    print(f"{name}: {len(rows)}")


def main():
    with open("model/meta.json", encoding="utf-8") as f:
        schedule = json.load(f)["sched_lookup"]
    train_count = Counter(code for stops in schedule.values() for code in stops)

    stations = read("station_full_names")
    names = dict(zip(stations.station_name, stations.station_full_name))
    save("stations", [
        {"code": c, "name": n, "alias": " ".join(aliases(c, n)), "trains": train_count[c]}
        for c, n in names.items()
    ])

    trains = []
    for t in read("train_details").drop_duplicates("train_no").itertuples():
        stops = sorted(schedule.get(t.train_no, {}).items(), key=lambda s: s[1]["station_no"])
        ends = [stops[0][0], stops[-1][0]] if stops else []
        words = aliases(t.train_no, t.train_name) + [names.get(c, c) for c in ends]
        trains.append({"code": t.train_no, "name": t.train_name, "alias": " ".join(words), "route": " → ".join(ends)})
    save("trains", trains)


if __name__ == "__main__":
    main()
