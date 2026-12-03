"""Per-Page settings live in pages/<name>.json."""
import json
from pathlib import Path


def load_page(name: str, root: Path) -> dict:
    path = Path(root) / "pages" / f"{name}.json"
    if not path.exists():
        raise ValueError(f"Unknown page '{name}' (no {path})")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["name"] = name
    return cfg
