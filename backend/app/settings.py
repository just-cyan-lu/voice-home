from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from .schemas import CommandResult, VoiceConfig


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
CONFIG_PATH = DATA_DIR / "config.json"
EVENTS_PATH = DATA_DIR / "events.json"


class ConfigStore:
    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> VoiceConfig:
        if not self.path.exists():
            return VoiceConfig()
        with self.path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return VoiceConfig.model_validate(data)

    def save(self, config: VoiceConfig) -> VoiceConfig:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(config.model_dump(), handle, ensure_ascii=False, indent=2)
        return config


class EventLogStore:
    def __init__(self, path: Path = EVENTS_PATH, limit: int = 200):
        self.path = path
        self.limit = limit
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> List[CommandResult]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8") as handle:
            raw: List[Dict[str, Any]] = json.load(handle)
        return [CommandResult.model_validate(item) for item in raw][-self.limit :]

    def append(self, result: CommandResult) -> List[CommandResult]:
        events = self.load()
        events.append(result)
        events = events[-self.limit :]
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump([item.model_dump(mode="json") for item in events], handle, ensure_ascii=False, indent=2)
        return events
