"""Public facade that wires all modules together (Member 4).

    from sip_assistant import SIPAssistant
    bot = SIPAssistant()
    print(bot.respond("I want to plan for retirement").text)

Heavy components (intent model, retriever, catalog) are built once per
process and shared by all sessions.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

from . import config
from .dialogue import DialogueManager
from .nlu import FAQRetriever, NLUPipeline
from .services import FundCatalogService, InvestorService, SIPService
from .session_store import SessionStore


@dataclass
class AssistantReply:
    text: str
    intent: str
    confidence: float
    entities: dict
    action: str
    latency_ms: float
    state: dict


@lru_cache(maxsize=1)
def _shared_components():
    catalog = FundCatalogService()
    nlu = NLUPipeline(catalog.aliases())
    retriever = FAQRetriever()
    investors = InvestorService()
    rules = json.loads((config.DATA_DIR / "rules.json").read_text(encoding="utf-8"))
    return catalog, nlu, retriever, investors, rules


class SIPAssistant:
    def __init__(self, session_id: str | None = None, sip_service: SIPService | None = None,
                 store: SessionStore | None = None):
        catalog, nlu, retriever, investors, rules = _shared_components()
        self.store = store or SessionStore()
        self.sip_service = sip_service or SIPService()
        self.manager = DialogueManager(nlu, catalog, investors, self.sip_service, rules, retriever)
        self.session_id = session_id or uuid.uuid4().hex[:8]
        self.state = self.store.load(self.session_id)

    def respond(self, text: str) -> AssistantReply:
        start = time.perf_counter()
        reply_text = self.manager.handle(self.state, text)
        latency = (time.perf_counter() - start) * 1000
        nlu = self.manager.last_nlu
        ent = nlu.entities
        entities = {**ent.slots}
        if ent.fund_matches:
            entities["fund_matches"] = ent.fund_matches
        if ent.choice is not None:
            entities["choice"] = ent.choice
        if ent.bare_numbers:
            entities["bare_numbers"] = ent.bare_numbers
        self.store.save(self.state)
        self.store.log_turn(self.session_id, {
            "ts": datetime.now().isoformat(timespec="seconds"), "turn": self.state.turn, "user": text,
            "norm": nlu.text.norm, "intent": nlu.intent.intent, "confidence": round(nlu.intent.confidence, 3),
            "intent_source": nlu.intent.source, "entities": entities, "action": self.manager.last_action,
            "awaiting": self.state.awaiting, "latency_ms": round(latency, 2), "bot": reply_text,
        })
        return AssistantReply(reply_text, nlu.intent.intent, nlu.intent.confidence, entities,
                              self.manager.last_action, latency, self.state.to_dict())

    def reset(self) -> None:
        self.state.reset()
        self.store.save(self.state)
