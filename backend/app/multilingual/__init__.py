import json
from pathlib import Path


def packs():
    data = {
        key: json.loads(
            Path(__file__).with_name(key + ".json").read_text(encoding="utf8")
        )
        for key in ("en", "hi", "kn", "or")
    }
    for pack in data.values():
        if pack.keys() != data["en"].keys() or not all(pack.values()):
            raise ValueError("Incomplete language resources")
    return data
