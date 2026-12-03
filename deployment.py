"""Read optional deployment settings without replacing an existing profile."""

import copy
import json
from pathlib import Path
from core import DEFAULT, validate


def load_initial_config(profile_path, seed_path=None):
    profile_path = Path(profile_path)
    if profile_path.exists():
        return validate(json.loads(profile_path.read_text(encoding="utf-8-sig")))
    if seed_path is None or not Path(seed_path).exists():
        return validate(DEFAULT)
    seed_path = Path(seed_path)
    config = validate(json.loads(seed_path.read_text(encoding="utf-8-sig")))
    for item in config["items"]:
        if not item.get("icon_path"):
            continue
        if Path(item["icon_path"]).is_absolute():
            continue
        item["icon_path"] = str((seed_path.parent / item["icon_path"]).resolve())
    return copy.deepcopy(config)
