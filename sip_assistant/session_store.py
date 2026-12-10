"""State persistence (Member 4).

The full dialogue state is written to runtime/sessions/<session_id>.json after
every turn, so a conversation can be resumed after a restart
(`python -m sip_assistant --session <id>`) and inspected for grading.
Each turn is also appended to runtime/logs/<session_id>.jsonl with intent,
confidence, entities, policy action and latency.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config
from .dialogue.state import DialogueState


class SessionStore:
    def __init__(self, root: Path | None = None):
        self.root = root or config.RUNTIME_DIR
        self.sessions_dir = self.root / "sessions"
        self.logs_dir = self.root / "logs"
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    def load(self, session_id: str) -> DialogueState:
        path = self.sessions_dir / f"{session_id}.json"
        if path.exists():
            return DialogueState.from_dict(json.loads(path.read_text(encoding="utf-8")))
        return DialogueState(session_id=session_id)

    def save(self, state: DialogueState) -> None:
        path = self.sessions_dir / f"{state.session_id}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def log_turn(self, session_id: str, record: dict) -> None:
        with (self.logs_dir / f"{session_id}.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
