"""Train and test the delay model: python train_delay_model.py [download folder]. Run build_data.py first."""
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from build_data import delay_history, read_delays
from delays import MODEL_FILE, STOPS, features

TEST_FROM = "2026-01-01"  # test only on days after everything the model learned from


def make_rows(delays, history, size):
    """Return the model inputs, the real delays and the usual delays for a random sample."""
    sample = delays.sample(min(size, len(delays)), random_state=42)
    X, y, usual = [], [], []
    for train, station, day, delay in zip(sample.train_no, sample.station_name, sample.date, sample.delay):
        stop, past = STOPS.get(train, {}).get(station), history.get((train, station))
        if stop and past:
            X.append(features(stop[0], len(STOPS[train]), past, day))
            y.append(delay)
            usual.append(past[0])
    return np.array(X, dtype=np.float32), np.array(y), np.array(usual)


def fit(delays):
    """Each row's history comes only from other months, so it never contains its own answer."""
    group = delays.date.dt.month % 3
    parts = [make_rows(delays[group == g], delay_history(delays[group != g]), 500_000) for g in range(3)]
    # absolute_error aims at the typical delay, so a few 10-hour delays don't distort it
    model = HistGradientBoostingRegressor(loss="absolute_error", max_iter=200, max_leaf_nodes=63,
                                          min_samples_leaf=200, random_state=42)
    return model.fit(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]))


def main():
    delays = read_delays()
    past, future = delays[delays.date < TEST_FROM], delays[delays.date >= TEST_FROM]
    X, actual, usual = make_rows(future, delay_history(past), 300_000)
    for name, guess in (("Always 0", 0), ("Usual delay", usual), ("Model", fit(past).predict(X))):
        print(f"{name:12} average error {np.abs(actual - guess).mean():.1f} min")

    joblib.dump(fit(delays), MODEL_FILE, compress=3)  # the shipped model learns from every date


if __name__ == "__main__":
    main()
