"""Station and train search over the files made by build_data.py."""
import json
import re
from pathlib import Path


def _load(name):
    items = json.loads((Path(__file__).parent / "data" / f"{name}.json").read_text(encoding="utf-8"))
    for item in items:
        # Leading space lets " DEL" match only the start of a word
        item["text"] = " " + " ".join(re.findall(r"\w+", f"{item['code']} {item['name']} {item.pop('alias')}"))
    return items


STATIONS = _load("stations")
TRAINS = _load("trains")


def search(items, query, limit=8):
    """Every typed word must match. Exact code comes first, then the busiest stations."""
    words = re.findall(r"\w+", query.upper())
    if not words:
        return []
    hits = [i for i in items if all(f" {w}" in i["text"] for w in words)] \
        or [i for i in items if all(w in i["text"] for w in words)]
    hits.sort(key=lambda i: (i["code"] != words[0], -i.get("trains", 0)))
    return [{k: i[k] for k in ("code", "name", "route") if k in i} for i in hits[:limit]]
