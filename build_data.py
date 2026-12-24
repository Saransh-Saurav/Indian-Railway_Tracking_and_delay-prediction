"""Build the files in data/. Run again only to refresh them: python build_data.py [download folder]"""
import json
import sys
from pathlib import Path
from urllib.request import urlretrieve

import pandas as pd
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

RAW = Path(sys.argv[1] if len(sys.argv) > 1 else "raw")
STOP = ["train_no", "station_name"]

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


def download(name):
    path = RAW / f"{name}.csv"
    if not path.exists():
        RAW.mkdir(exist_ok=True)
        print(f"Downloading {name} ...")
        part = path.with_suffix(".part")
        urlretrieve(f"{KAGGLE}/{name}.csv", part)
        part.rename(path)  # a half-finished download never looks complete
    return path


def read(name):
    # keep_default_na=False: otherwise pandas reads a station code like "NA" as an empty value
    table = pd.read_csv(download(name), dtype=str, keep_default_na=False)
    if "train_no" in table:
        table["train_no"] = table.train_no.str.zfill(5)  # some files drop the leading zero
    return table


def read_delays():
    """Read the 1 GB file once in small pieces, then reuse a compact copy."""
    compact = RAW / "delay.parquet"
    if not compact.exists():
        types = {"date": "date32", "station_name": "string", "delay": "float32", "train_no": "string"}
        options = pacsv.ConvertOptions(column_types=types, include_columns=list(types))
        reader = pacsv.open_csv(download("combined_delay"), convert_options=options)
        with pq.ParquetWriter(compact, reader.schema) as writer:
            for batch in reader:
                writer.write_batch(batch)
    # Dictionary columns store each repeated name once, which saves gigabytes of memory
    table = pq.read_table(compact, columns=["date", "delay", *STOP], read_dictionary=STOP)
    return table.to_pandas(date_as_object=False).dropna(subset=["delay"])


def delay_history(delays):
    """{(train, station): [usual delay, bad-day delay, % over 30 min late, runs, [usual delay Mon..Sun]]}"""
    delays = delays.assign(late=delays.delay > 30, weekday=delays.date.dt.dayofweek)
    groups = delays.groupby(STOP, observed=True)
    stats = pd.DataFrame({
        "usual": groups.delay.median(), "bad": groups.delay.quantile(0.9),
        "late": groups.late.mean() * 100, "runs": groups.delay.count(),
    })
    for day in range(7):
        on_day = delays[delays.weekday == day].groupby(STOP, observed=True).delay.median()
        stats[day] = on_day.reindex(stats.index).fillna(stats.usual)  # it may never run on this weekday
    stats = stats[stats.runs >= 10].round().astype(int)
    return {key: [*row[:4], row[4:]] for key, row in zip(stats.index, stats.to_numpy().tolist())}


def save(name, rows):
    with open(f"data/{name}.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, separators=(",", ":"))
    print(f"{name}: {len(rows)}")


def main():
    history = delay_history(read_delays())

    schedule = read("combined_schedule")
    train_count = schedule.station_name.value_counts().to_dict()
    # {train: {station: [stop number, then the delay_history values]}}
    stops = {}
    for train, station, number in zip(schedule.train_no, schedule.station_name, schedule.station_no):
        stops.setdefault(train, {})[station] = [int(number), *history.get((train, station), [])]
    save("stops", stops)

    stations = read("station_full_names")
    names = dict(zip(stations.station_name, stations.station_full_name))
    save("stations", [
        {"code": c, "name": n, "alias": " ".join(aliases(c, n)), "trains": train_count.get(c, 0)}
        for c, n in names.items()
    ])

    trains = []
    for t in read("train_details").drop_duplicates("train_no").itertuples():
        codes = sorted(stops.get(t.train_no, {}).items(), key=lambda s: s[1][0])
        ends = [codes[0][0], codes[-1][0]] if codes else []
        words = aliases(t.train_no, t.train_name) + [names.get(c, c) for c in ends]
        trains.append({"code": t.train_no, "name": t.train_name, "alias": " ".join(words), "route": " → ".join(ends)})
    save("trains", trains)


if __name__ == "__main__":
    main()
