"""Remembers recent story titles so the bot does not repeat itself."""
import json
from pathlib import Path


def load(path) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    return list(json.loads(p.read_text(encoding="utf-8")))


def add(titles: list[str], title: str, keep: int = 60) -> list[str]:
    return (list(titles) + [title])[-keep:]


def save(path, titles: list[str]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(titles, ensure_ascii=False, indent=1), encoding="utf-8")
