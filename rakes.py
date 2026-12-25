"""Which train brings the coaches of another train. build_rakes.py makes data/rakes.json."""
import json
from pathlib import Path

import numpy as np

READY = 45  # minutes usually needed to clean and prepare the coaches

RAKES_FILE = Path(__file__).parent / "data" / "rakes.json"
# {train: [incoming train, planned minutes between them, days between their start dates]}
RAKES = json.loads(RAKES_FILE.read_text(encoding="utf-8")) if RAKES_FILE.exists() else {}


def late_start(arrival_delay, gap):
    """Expected late start when the coaches arrive this late, after using up the spare time."""
    return np.maximum(arrival_delay - gap + min(READY, gap), 0)  # some plans allow less than 45 minutes
