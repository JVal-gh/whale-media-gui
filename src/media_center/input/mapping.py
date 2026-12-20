import json
from pathlib import Path


def load_mapping():
    return json.loads(Path(__file__).with_name("mapping.json").read_text(encoding="utf-8"))
