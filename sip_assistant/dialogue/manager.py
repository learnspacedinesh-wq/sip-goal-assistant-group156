"""Dialogue manager / policy.

One call to `handle()` = one user turn:

  1. NLU          : intent + entities (with the current `awaiting` as context)
  2. Global moves  : restart, goodbye
  3. Confirmation  : a pending action is executed ONLY on an explicit "yes"
  4. Clarification : resolve an ambiguous number / fund mention from last turn
  5. Side questions: FAQ (retrieval with citation), help, out-of-scope
  6. Task routing  : plan -> setup -> done, or modify / view
  7. Slot filling  : validate each value, apply corrections, invalidate dependents
  8. Next action   : ask for the next missing slot, show projection, offer funds,
                     look up investor, or ask for confirmation

The policy is a deterministic, frame-based (slot-filling) design: the same
inputs always give the same output, which keeps tests reproducible and means
the assistant can never claim an action that the mock service did not return.
"""
from __future__ import annotations

import re
from datetime import date

from .. import config
from ..engine import project, sip_future_value
from ..nlu import WEAK_SLOTS, ExtractionContext, FAQRetriever, NLUPipeline, NLUResult
from ..response import format_horizon, inr, inr_short, ordinal
from ..response import templates as T
from ..services import (FundCatalogService, InvestorService, NotFoundError, ServiceError,
                        ServiceUnavailableError, SIPService)
from .state import PLAN_SLOTS, DialogueState
from .validators import SlotValidator

APPLY_ORDER = ["goal_type", "horizon_months", "monthly_amount", "target_amount",
               "risk_profile", "fund_id", "sip_day", "investor_id"]
SIDE_INTENTS = {"faq", "out_of_scope", "help", "greet"}


class DialogueManager:
    def __init__(self, nlu: NLUPipeline, catalog: FundCatalogService, investors: InvestorService,
                 sips: SIPService, rules: dict, retriever: FAQRetriever):
        self.nlu, self.catalog, self.investors, self.sips = nlu, catalog, investors, sips
        self.rules, self.retriever = rules, retriever
        self.validator = SlotValidator(rules)
        self.last_nlu: NLUResult | None = None
        self.last_action: str = ""

    # ======================================================================
    # entry point
    # ======================================================================
    def handle(self, state: DialogueState, user_text: str) -> str:
        state.turn += 1
        ctx = ExtractionContext(awaiting=state.awaiting, today=config.today())
        nlu = self.nlu.parse(user_text, ctx)
        self.last_nlu = nlu
        notes: list[str] = []
        reply = self._dispatch(state, nlu, notes)
        text = "\n".join([*notes, reply]).strip()
        state.history.append({"turn": state.turn, "user": user_text, "bot": text,
                              "intent": nlu.intent.intent, "action": self.last_action})
        return text

    # ======================================================================
    # dispatch
    # ======================================================================
    def _dispatch(self, state: DialogueState, nlu: NLUResult, notes: list[str]) -> str:
        intent, ent = nlu.intent.intent, nlu.entities
        self.last_action = "respond"
        if not nlu.text.norm:
            return f"{T.NOT_UNDERSTOOD} {self._resume(state)}".strip()

        # -- global moves --------------------------------------------------------
        if intent == "restart":
            state.reset()
            self.last_action = "restart"
            return "Okay, I've cleared everything and we're starting fresh.\n" + T.QUESTIONS["goal_type"]
        if intent == "goodbye":
            self.last_action = "close"
            return self._closing_summary(state)

        # -- pending confirmation ------------------------------------------------
        if state.pending_action and not nlu.has_strong_values and not ent.slots:
            if intent == "affirm":
                return self._execute(state)
            if intent == "deny":
                kind = "SIP" if state.pending_action["type"] == "create_sip" else "change"
                state.pending_action = None
                state.awaiting = None
                self.last_action = "cancel_pending"
                return (f"No problem - I have NOT submitted the {kind}. Tell me what you'd like to change "
                        "(e.g. 'make it 15 years' or 'use the 10th'), or say 'start over'.")

        # -- offer to set up a SIP after showing a projection -------------------------
        if state.offer == "setup" and intent == "affirm":
            state.offer, state.task = None, "setup"
            if not ent.has_values:
                return self._next(state, notes)
        if state.offer == "setup" and not nlu.has_strong_values and not ent.slots:
            if intent == "deny":
                state.offer = None
                state.awaiting = None
                self.last_action = "close_plan_only"
                return ("Okay, I won't set anything up. Your plan stays as a projection only.\n"
                        + self._plan_summary(state)
                        + "\nYou can change any detail (e.g. 'make it 15 years') or say 'set up SIP' later.")

        # -- clarification from the previous turn -----------------------------------
        if state.clarification:
            question = self._resolve_clarification(state, nlu)
            if question:
                return question

        # -- side questions ------------------------------------------------------
        strong_slots = {k for k in ent.slots if k not in WEAK_SLOTS} or ent.fund_matches
        if intent == "out_of_scope" and not strong_slots:
            self.last_action = "out_of_scope"
            return f"{T.OUT_OF_SCOPE}\n{self._resume(state)}".strip()
        if not nlu.has_strong_values and (intent in SIDE_INTENTS or intent == "unknown"):
            side = self._side_reply(state, nlu)
            if side is not None:
                return side

        # -- task routing --------------------------------------------------------
        if intent == "view_sip" or (state.awaiting == "view_id" and
                                    ({"sip_id", "investor_id"} & set(ent.slots))):
            return self._view(state, nlu)
        if intent == "modify_sip" or (state.task == "done" and
                                      ({"monthly_amount", "sip_day"} & set(ent.slots) or ent.bare_numbers)):
            if state.task != "modify":
                state.task = "modify"
                state.modify = {"sip_id": state.active_sip_id, "investor_id": state.slots.get("investor_id"),
                                "monthly_amount": None, "sip_day": None}
        elif intent == "setup_sip" and state.task in (None, "plan", "done", "modify"):
            if state.task == "done":     # a second SIP in the same session
                for s in ("fund_id", "sip_day"):
                    state.clear_slot(s)
            state.task, state.offer = "setup", None
        if state.task is None:
            state.task = "plan"
        if state.task == "done":
            self.last_action = "already_done"
            return (f"Your SIP {state.active_sip_id} is already registered, so I won't create it again. "
                    "For an existing SIP I can change the monthly amount or the debit date "
                    "(e.g. 'make it 10000' or 'move it to the 15th'), or say 'set up SIP' for a new one.")

        # -- slot filling ------------------------------------------------------
        if state.task == "modify":
            self._apply_modify_entities(state, nlu, notes)
            return self._next_modify(state, notes)
        self._apply_entities(state, nlu, notes)
        return self._next(state, notes)

    # ======================================================================
    # side replies: FAQ, help, greeting, not understood
    # ======================================================================
    def _side_reply(self, state: DialogueState, nlu: NLUResult) -> str | None:
        intent = nlu.intent.intent
        resume = self._resume(state)
        if intent == "greet" and not nlu.entities.slots:
            self.last_action = "greet"
            return f"Hello! {resume or T.GREETING_SHORT}"
        if intent == "help":
            self.last_action = "help"
            return f"{T.HELP}\n{resume}".strip()
        if intent == "faq" or (intent == "unknown" and not nlu.entities.slots):
            hit = self.retriever.search(nlu.text.norm)
            if hit:
                self.last_action = f"faq:{hit.article_id}"
                return f"{hit.answer} [{hit.article_id}]\n{resume}".strip()
            if intent == "faq":
                self.last_action = "faq_miss"
                return ("I don't have that in my SIP knowledge base, so I won't guess. "
                        f"{resume}").strip()
        if intent == "unknown" and not nlu.entities.slots:
            if state.awaiting == "goal_type" and len(nlu.text.tokens) <= 8:
                return None   # treat as a free-text goal label in _apply_entities
            self.last_action = "not_understood"
            return f"{T.NOT_UNDERSTOOD} {resume or 'Type help to see what I can do.'}".strip()
        return None

    def _resume(self, state: DialogueState) -> str:
        """The question that brings the user back to the task after a side turn."""
        if state.pending_action:
            return "Shall I go ahead with the request above? (yes / no)"
        if state.offer == "setup":
            return "Would you like me to set up this SIP? (yes / no)"
        if state.awaiting in T.QUESTIONS:
            return T.QUESTIONS[state.awaiting]
        if state.awaiting == "fund_choice":
            return "Please pick one of the funds listed above (option number or name)."
        if state.awaiting == "risk_profile":
            return "Which risk profile suits you - conservative, moderate or aggressive?"
        return ""

    # ======================================================================
    # clarification handling
    # ======================================================================
    def _resolve_clarification(self, state: DialogueState, nlu: NLUResult) -> str | None:
        """Returns a re-ask string, or None if resolved (entities updated in place)."""
        c, ent, norm = state.clarification, nlu.entities, nlu.text.norm
        if nlu.intent.intent == "deny" and not ent.has_values:
            state.clarification = None
            return "Okay, I've ignored that. " + self._resume(state)
        if c["type"] == "fund":
            options = c["options"]
            pick = None
            idx = ent.choice or (int(ent.bare_numbers[0]) if ent.bare_numbers else None)
            if idx is not None and (idx == -1 or 1 <= idx <= len(options)):
                pick = options[idx - 1] if idx != -1 else options[-1]
            elif ent.fund_matches:
                common = [f for f in ent.fund_matches if f in options]
                pick = common[0] if len(common) == 1 else None
            if pick:
                state.clarification = None
                ent.fund_matches, ent.choice, ent.bare_numbers = [pick], None, []
                return None
            return self._fund_clarification_question(options)

        if c["type"] == "number":
            value, options = c["value"], c["options"]
            if any(s in ent.slots for s in options):
                state.clarification = None
                return None
            keyword_map = [("horizon_months", r"\b(year|years|horizon|duration|long|time)\b"),
                           ("sip_day", r"\b(date|day|debit)\b"),
                           ("target_amount", r"\b(target|corpus|goal)\b"),
                           ("monthly_amount", r"\b(amount|rupees?|rs|monthly|month|invest)\b")]
            chosen = None
            for slot, pattern in keyword_map:
                if slot in options and re.search(pattern, norm):
                    chosen = slot
                    break
            if chosen is None and ent.choice and 1 <= ent.choice <= len(options):
                chosen = options[ent.choice - 1]
            if chosen:
                state.clarification = None
                ent.slots[chosen] = self._number_for_slot(chosen, value)
                ent.bare_numbers = []
                return None
            return self._number_clarification_question(value, options)
        state.clarification = None
        return None

    @staticmethod
    def _number_for_slot(slot: str, value: float):
        return int(round(value * 12)) if slot == "horizon_months" else int(round(value))

    @staticmethod
    def _number_clarification_question(value: float, options: list[str]) -> str:
        v = int(value) if float(value).is_integer() else value
        phrases = {"horizon_months": f"{v} years for the horizon",
                   "monthly_amount": f"{inr(value)} per month",
                   "target_amount": f"a target of {inr(value)}",
                   "sip_day": f"the {ordinal(int(value))} as the debit date"}
        return "Just to be sure - did you mean " + " or ".join(phrases[o] for o in options) + "?"

    def _fund_clarification_question(self, options: list[str]) -> str:
        lines = ["That matches more than one fund - which one did you mean?"]
        for n, fid in enumerate(options, 1):
            f = self.catalog.get(fid)
            lines.append(f"  {n}. {f['name']} (min SIP {inr(f['min_sip'])}, sample return "
                         f"{self.catalog.sample_rate(fid):.1f}% p.a.)")
        return "\n".join(lines)

    # ======================================================================
    # slot filling for plan / setup
    # ======================================================================
    def _apply_entities(self, state: DialogueState, nlu: NLUResult, notes: list[str]) -> None:
        ent = nlu.entities
        slots = {k: v for k, v in ent.slots.items() if k != "sip_id"}
        self._invalid_slots = []

        # fund mention: one match -> slot, several -> ask which
        if ent.fund_matches:
            if len(ent.fund_matches) == 1:
                slots["fund_id"] = ent.fund_matches[0]
            else:
                state.clarification = {"type": "fund", "options": list(ent.fund_matches)}
        elif ent.choice is not None and state.awaiting == "fund_choice" and state.candidates:
            n = ent.choice
            if n == -1 or 1 <= n <= len(state.candidates):
                slots["fund_id"] = state.candidates[n - 1] if n != -1 else state.candidates[-1]
            else:
                notes.append(f"Please choose an option between 1 and {len(state.candidates)}.")

        # numbers without a unit ("make it 15") are resolved from context
        if ent.bare_numbers and not state.clarification:
            self._interpret_bare_number(state, ent.bare_numbers[0], nlu, slots, notes)

        # free-text goal ("my sister's startup") when we asked for the goal
        if (state.awaiting == "goal_type" and "goal_type" not in slots and not slots
                and nlu.intent.intent in ("unknown", "inform", "plan_goal")
                and not ent.has_values and len(nlu.text.tokens) <= 8):
            slots["goal_type"] = "other"
            state.goal_label = nlu.text.raw.strip().rstrip(".")

        for slot in APPLY_ORDER:
            if slot not in slots:
                continue
            ok, value, error = self.validator.validate(slot, slots[slot])
            if not ok:
                notes.append(error)
                state.awaiting = slot
                self._invalid_slots.append(slot)
                continue
            old = state.slots.get(slot)
            change = state.set_slot(slot, value)
            if change.is_correction:
                notes.append(T.correction_ack(slot, self._vt(state, slot, old), self._vt(state, slot, value)))
            if slot == "goal_type" and value != "other":
                state.goal_label = None
            if slot == "fund_id" and state.task == "plan":
                state.task, state.offer = "setup", None

    def _interpret_bare_number(self, state: DialogueState, value: float, nlu: NLUResult,
                               slots: dict, notes: list[str]) -> None:
        aw = state.awaiting
        if aw == "fund_choice" and state.candidates and 1 <= value <= len(state.candidates):
            slots["fund_id"] = state.candidates[int(value) - 1]
            return
        if aw in ("horizon_months", "monthly_amount", "target_amount", "sip_day"):
            slots.setdefault(aw, self._number_for_slot(aw, value))
            return
        plausible = []
        if 1 <= value <= 40:
            plausible.append("horizon_months")
        if value >= 500:
            plausible.append("monthly_amount")
        if value >= 10_000 and state.slots.get("target_amount") is not None:
            plausible.append("target_amount")
        if 1 <= value <= 28 and float(value).is_integer() and state.task == "setup":
            plausible.append("sip_day")
        plausible = [p for p in plausible if p not in slots]
        if nlu.entities.is_correction and state.last_slot_changed in plausible:
            slots[state.last_slot_changed] = self._number_for_slot(state.last_slot_changed, value)
        elif len(plausible) == 1:
            slots[plausible[0]] = self._number_for_slot(plausible[0], value)
        elif not plausible:
            notes.append(f"I'm not sure what {value:g} refers to here.")
        else:
            state.clarification = {"type": "number", "value": value, "options": plausible}

    def _vt(self, state: DialogueState, slot: str, value) -> str:
        fund_name = self.catalog.get(value)["name"] if slot == "fund_id" and value else None
        return T.value_text(slot, value, state.goal_label, self.rules["goal_types"], fund_name)

    # ======================================================================
    # next action for plan / setup
    # ======================================================================
    def _next(self, state: DialogueState, notes: list[str]) -> str:
        if state.clarification:
            self.last_action = "clarify"
            c = state.clarification
            if c["type"] == "fund":
                state.awaiting = "fund_choice"
                state.candidates = list(c["options"])
                return self._fund_clarification_question(c["options"])
            return self._number_clarification_question(c["value"], c["options"])

        missing = state.missing(PLAN_SLOTS)
        if missing:
            invalid_first = [m for m in missing if m in getattr(self, "_invalid_slots", [])]
            slot = (invalid_first or missing)[0]
            state.awaiting = slot
            self.last_action = f"ask:{slot}"
            captured = self._captured_summary(state)
            return (f"Got it - {captured}.\n" if captured and self.last_nlu.entities.slots else "") + T.QUESTIONS[slot]

        parts = []
        if state.task == "setup":
            parts.extend(self._check_fund(state))
        if state.projection is None:
            self._compute_projection(state)
        self._skip_if_already_seen(state)
        if state.task == "plan":
            if state.projection_shown:
                self.last_action = "remind_offer"
                return ("Your plan is ready. Say 'set up SIP' to register it, change any detail "
                        "(e.g. 'make it 15 years'), or ask me a question.")
            self._mark_shown(state)
            state.offer, state.awaiting = "setup", "setup_offer"
            self.last_action = "show_projection"
            return (self._projection_text(state) +
                    "\nWould you like me to set up this SIP? (yes / no) - you can also change any detail first.")
        if not state.projection_shown:
            parts.append(self._projection_text(state))
            self._mark_shown(state)
        return "\n".join(parts + [self._next_setup(state)])

    @staticmethod
    def _projection_key(state: DialogueState) -> list:
        s = state.slots
        return [s["monthly_amount"], s["horizon_months"], s["target_amount"], s["fund_id"]]

    def _mark_shown(self, state: DialogueState) -> None:
        state.projection_shown = True
        state.shown_projection_key = self._projection_key(state)

    def _skip_if_already_seen(self, state: DialogueState) -> None:
        """Don't repeat a projection the user has already seen with identical inputs."""
        if not state.projection_shown and state.shown_projection_key == self._projection_key(state):
            state.projection_shown = True

    def _next_setup(self, state: DialogueState) -> str:
        s = state.slots
        if s["risk_profile"] is None:
            state.awaiting = "risk_profile"
            self.last_action = "ask:risk_profile"
            suggested = self._suggest_profile(s["horizon_months"])
            return T.risk_question(suggested, format_horizon(s["horizon_months"]))

        warnings = self._check_fund(state)
        if s["fund_id"] is None:
            options = self.catalog.suggest(s["risk_profile"], s["horizon_months"], s["monthly_amount"])
            if not options:
                state.awaiting = None
                self.last_action = "no_fund_available"
                return "\n".join(warnings + [
                    f"No open fund in the catalog fits a {s['risk_profile']} profile with a horizon of "
                    f"{format_horizon(s['horizon_months'])} and {inr(s['monthly_amount'])}/month. "
                    "You could choose a longer horizon, a different risk profile or a higher amount."])
            state.candidates = [f["fund_id"] for f in options]
            state.awaiting = "fund_choice"
            self.last_action = "lookup:fund_catalog"
            rates = {f["fund_id"]: self.catalog.sample_rate(f["fund_id"]) for f in options}
            article = "an" if s["risk_profile"][0] in "aeiou" else "a"
            context = (f"{article} {s['risk_profile']} profile, a horizon of {format_horizon(s['horizon_months'])} "
                       f"and {inr(s['monthly_amount'])}/month")
            return "\n".join(warnings + [T.fund_options_text(options, rates, context)])

        if state.projection is None:
            self._compute_projection(state)
            self._skip_if_already_seen(state)
            if not state.projection_shown:
                warnings.append(self._projection_text(state))
                self._mark_shown(state)

        if s["sip_day"] is None:
            state.awaiting = "sip_day"
            self.last_action = "ask:sip_day"
            fund = self.catalog.get(s["fund_id"])
            return "\n".join(warnings + [f"Great, {fund['name']} it is. " + T.QUESTIONS["sip_day"]])

        if s["investor_id"] is None:
            state.awaiting = "investor_id"
            self.last_action = "ask:investor_id"
            return "\n".join(warnings + [T.QUESTIONS["investor_id"]])

        if state.investor_check is None:
            self.last_action = "lookup:investor"
            try:
                investor = self.investors.lookup(s["investor_id"])
            except NotFoundError as e:
                s["investor_id"] = None
                state.awaiting = "investor_id"
                return "\n".join(warnings + [f"{e.message} Please check the ID (format INV + 4 digits)."])
            ok, reason = self.investors.can_register_sip(investor)
            state.investor_check = {"investor_id": investor["investor_id"], "ok": ok, "reason": reason,
                                    "name": investor["name"]}
            if not ok:
                s["investor_id"] = None
                state.investor_check = None
                state.awaiting = "investor_id"
                self.last_action = "blocked:kyc"
                return "\n".join(warnings + [
                    f"I can't register a SIP for {investor['investor_id']}: {reason} [KB-08] "
                    "Your goal plan is kept - you can share a different investor ID, or say 'bye' "
                    "to finish with a plan-only summary."])

        # everything is valid -> ask for explicit confirmation
        payload = {"investor_id": s["investor_id"], "fund_id": s["fund_id"], "monthly_amount": s["monthly_amount"],
                   "sip_day": s["sip_day"], "goal_type": s["goal_type"], "horizon_months": s["horizon_months"]}
        state.pending_action = {"type": "create_sip", "payload": payload}
        state.awaiting = "confirmation"
        self.last_action = "confirm:create_sip"
        scen = state.projection["scenarios"][0]
        text = T.create_confirmation(
            payload, self.catalog.get(s["fund_id"])["name"], state.investor_check["name"],
            self._vt(state, "goal_type", s["goal_type"]), format_horizon(s["horizon_months"]),
            self.sips.first_debit_date(s["sip_day"]).isoformat(), scen["corpus"], scen["rate"],
            inr_short(s["target_amount"]) if s["target_amount"] else None)
        return "\n".join(warnings + [text])

    def _check_fund(self, state: DialogueState) -> list[str]:
        """Re-check the chosen fund against the current horizon / amount / risk profile."""
        s = state.slots
        if not s["fund_id"] or state.fund_check is not None:
            return []
        issues = self.catalog.check_suitability(s["fund_id"], s["horizon_months"], s["monthly_amount"],
                                                s["risk_profile"])
        state.fund_check = {"fund_id": s["fund_id"], "ok": not issues, "issues": issues}
        if not issues:
            return []
        s["fund_id"] = None                   # dependent value is no longer valid
        state.projection = None
        state.pending_action = None
        return ["Note: " + " ".join(issues) + " So I can't use that fund."]

    def _suggest_profile(self, horizon_months: int) -> str:
        years = horizon_months / 12
        for rule in self.rules["risk_suggestion_by_horizon"]:
            if years <= rule["max_years"]:
                return rule["profile"]
        return "moderate"

    # ======================================================================
    # projection helpers
    # ======================================================================
    def _compute_projection(self, state: DialogueState) -> None:
        s = state.slots
        inflation = self.catalog.returns["inflation_rate"]
        if s["fund_id"]:
            name = self.catalog.get(s["fund_id"])["name"]
            rates, headline = {name: self.catalog.sample_rate(s["fund_id"])}, name
        else:
            rates = self.catalog.profile_rates()
            headline = s["risk_profile"].capitalize() if s["risk_profile"] else None
        proj = project(s["monthly_amount"], s["horizon_months"], rates, s["target_amount"], headline, inflation)
        state.projection = proj.to_dict()
        state.projection_shown = False
        self.last_action = "tool:projection"

    def _projection_text(self, state: DialogueState) -> str:
        s = state.slots
        fund_name = self.catalog.get(s["fund_id"])["name"] if s["fund_id"] else None
        return T.projection_text(state.projection, self._vt(state, "goal_type", s["goal_type"]), fund_name)

    def _captured_summary(self, state: DialogueState) -> str:
        parts = []
        for slot in ("goal_type", "target_amount", "horizon_months", "monthly_amount"):
            if state.slots.get(slot) is not None:
                parts.append(f"{T.SLOT_NAMES[slot]}: {self._vt(state, slot, state.slots[slot])}")
        return ", ".join(parts)

    # ======================================================================
    # modify existing SIP
    # ======================================================================
    def _apply_modify_entities(self, state: DialogueState, nlu: NLUResult, notes: list[str]) -> None:
        ent, m = nlu.entities, state.modify
        if "sip_id" in ent.slots and ent.slots["sip_id"] != m["sip_id"]:
            m["sip_id"] = ent.slots["sip_id"]
            state.pending_action = None
        if "investor_id" in ent.slots:
            m["investor_id"] = ent.slots["investor_id"]
        if state.awaiting == "sip_choice" and state.candidates:
            idx = ent.choice or (int(ent.bare_numbers[0]) if ent.bare_numbers and ent.bare_numbers[0] <= 9 else None)
            if idx is not None and (idx == -1 or 1 <= idx <= len(state.candidates)):
                m["sip_id"] = state.candidates[idx - 1] if idx != -1 else state.candidates[-1]
                ent.bare_numbers = []
        changes = {k: ent.slots[k] for k in ("monthly_amount", "sip_day") if k in ent.slots}
        for value in ent.bare_numbers:       # "make it 20" -> only a debit day is plausible
            if value >= 500 and "monthly_amount" not in changes:
                changes["monthly_amount"] = int(value)
            elif 1 <= value <= 28 and "sip_day" not in changes:
                changes["sip_day"] = int(value)
        for slot, value in changes.items():
            ok, value, error = self.validator.validate(slot, value)
            if not ok:
                notes.append(error)
                continue
            if m[slot] is not None and m[slot] != value:
                notes.append(T.correction_ack(slot, T.value_text(slot, m[slot]), T.value_text(slot, value)))
                state.corrections.append({"turn": state.turn, "slot": f"modify.{slot}", "old": m[slot], "new": value})
            m[slot] = value
            state.pending_action = None

    def _next_modify(self, state: DialogueState, notes: list[str]) -> str:
        m = state.modify
        if not m["sip_id"]:
            if m["investor_id"]:
                self.last_action = "lookup:investor_sips"
                try:
                    self.investors.lookup(m["investor_id"])
                except NotFoundError as e:
                    m["investor_id"] = None
                    state.awaiting = "modify_id"
                    return f"{e.message} Please check the investor ID or give the SIP ID instead."
                active = [x for x in self.sips.list_for_investor(m["investor_id"]) if x["status"] == "ACTIVE"]
                if not active:
                    state.task, state.awaiting = None, None
                    return f"I couldn't find any active SIPs for {m['investor_id']}. Would you like to plan a new goal?"
                if len(active) == 1:
                    m["sip_id"] = active[0]["sip_id"]
                else:
                    state.candidates = [x["sip_id"] for x in active]
                    state.awaiting = "sip_choice"
                    self.last_action = "clarify:sip_choice"
                    lines = [f"{m['investor_id']} has {len(active)} active SIPs - which one do you want to change?"]
                    for n, x in enumerate(active, 1):
                        lines.append(f"  {n}. {T.sip_line(x, self.catalog.get(x['fund_id'])['name'])}")
                    return "\n".join(lines)
            else:
                state.awaiting = "modify_id"
                self.last_action = "ask:modify_id"
                return ("Which SIP would you like to change? Please give the SIP ID (e.g. SIP100045) "
                        "or your investor ID.")
        self.last_action = "lookup:sip"
        try:
            sip = self.sips.get_sip(m["sip_id"])
        except NotFoundError as e:
            m["sip_id"] = None
            state.awaiting = "modify_id"
            return f"{e.message} Please check the SIP ID, or give your investor ID so I can list your SIPs."
        fund = self.catalog.get(sip["fund_id"])
        if sip["status"] != "ACTIVE":
            state.task = None
            return f"{sip['sip_id']} is {sip['status']}, so it can't be modified."
        if m["monthly_amount"] is None and m["sip_day"] is None:
            state.awaiting = "modify_change"
            self.last_action = "ask:modify_change"
            return (f"Found it: {T.sip_line(sip, fund['name'])}.\n"
                    "What would you like to change - the monthly amount or the debit date?")
        if m["monthly_amount"] == sip["monthly_amount"]:
            m["monthly_amount"] = None
        if m["sip_day"] == sip["sip_day"]:
            m["sip_day"] = None
        if m["monthly_amount"] is None and m["sip_day"] is None:
            state.awaiting = "modify_change"
            return "That's the same as the current value, so nothing would change. What new value would you like?"
        if m["monthly_amount"] is not None:
            issues = self.catalog.check_suitability(sip["fund_id"], None, m["monthly_amount"], None)
            issues = [i for i in issues if "minimum SIP" in i]
            if issues:
                m["monthly_amount"] = None
                state.awaiting = "modify_change"
                return issues[0] + " Please give a different amount."
        rate = self.catalog.sample_rate(sip["fund_id"])
        months_left = self._months_left(sip)
        new_amount = m["monthly_amount"] or sip["monthly_amount"]
        old_corpus = sip_future_value(sip["monthly_amount"], rate, months_left)
        new_corpus = sip_future_value(new_amount, rate, months_left)
        changes = {"monthly_amount": m["monthly_amount"], "sip_day": m["sip_day"]}
        state.pending_action = {"type": "modify_sip", "payload": {"sip_id": sip["sip_id"], **changes}}
        state.awaiting = "confirmation"
        self.last_action = "confirm:modify_sip"
        return T.modify_confirmation(sip, fund["name"], changes, old_corpus, new_corpus, rate, months_left)

    @staticmethod
    def _months_left(sip: dict) -> int:
        start = date.fromisoformat(sip["start_date"])
        today = config.today()
        elapsed = max(0, (today.year - start.year) * 12 + today.month - start.month)
        return max(1, sip["horizon_months"] - elapsed)

    # ======================================================================
    # actions (the only place that writes through a service)
    # ======================================================================
    def _execute(self, state: DialogueState) -> str:
        action = state.pending_action
        p = action["payload"]
        self.last_action = f"tool:{action['type']}"
        try:
            if action["type"] == "create_sip":
                rec = self.sips.create_sip(**p)
            else:
                rec = self.sips.modify_sip(p["sip_id"], p.get("monthly_amount"), p.get("sip_day"))
        except ServiceUnavailableError as e:
            self.last_action += ":unavailable"
            what = "registered" if action["type"] == "create_sip" else "changed"
            return (f"Sorry, {e.message[0].lower() + e.message[1:]} Your SIP has NOT been {what}. "
                    "Say 'retry' to try again, or 'no' to cancel.")
        except ServiceError as e:
            state.pending_action = None
            state.awaiting = None
            self.last_action += ":rejected"
            return f"The SIP service rejected the request: {e.message} Nothing was submitted."

        fund_name = self.catalog.get(rec["fund_id"])["name"]
        state.pending_action, state.awaiting, state.task = None, None, "done"
        state.active_sip_id = rec["sip_id"]
        if action["type"] == "create_sip":
            summary = f"Registered {T.sip_line(rec, fund_name)}"
            reply = T.created_text(rec, fund_name)
        else:
            reply = T.modified_text(rec, fund_name)
            summary = reply.splitlines()[0].replace("Done - the SIP service updated", "Modified")
            state.modify.update({"monthly_amount": None, "sip_day": None})
        state.completed_actions.append({"turn": state.turn, "action": action["type"], "sip_id": rec["sip_id"],
                                        "result": "OK", "summary": summary})
        return reply

    # ======================================================================
    # view
    # ======================================================================
    def _view(self, state: DialogueState, nlu: NLUResult) -> str:
        ent = nlu.entities.slots
        sip_id = ent.get("sip_id") or (None if "investor_id" in ent else state.active_sip_id)
        investor_id = ent.get("investor_id") or state.slots.get("investor_id") or state.modify.get("investor_id")
        self.last_action = "lookup:view"
        if sip_id:
            try:
                sip = self.sips.get_sip(sip_id)
            except NotFoundError as e:
                state.awaiting = "view_id"
                return f"{e.message} Please check the ID."
            state.awaiting = None
            fund = self.catalog.get(sip["fund_id"])["name"]
            return (f"{T.sip_line(sip, fund)}.\n  Started {sip['start_date']}, goal: "
                    f"{self.rules['goal_types'].get(sip['goal_type'], sip['goal_type'])}, horizon "
                    f"{format_horizon(sip['horizon_months'])}, changes so far: {len(sip.get('history', []))}.")
        if investor_id:
            try:
                self.investors.lookup(investor_id)
            except NotFoundError as e:
                state.awaiting = "view_id"
                return e.message
            sips = self.sips.list_for_investor(investor_id)
            state.awaiting = None
            if not sips:
                return f"There are no SIPs registered for {investor_id}."
            lines = [f"SIPs for {investor_id}:"]
            lines += [f"  - {T.sip_line(x, self.catalog.get(x['fund_id'])['name'])}" for x in sips]
            return "\n".join(lines)
        state.awaiting = "view_id"
        return "Sure - please give the SIP ID (e.g. SIP100045) or your investor ID."

    # ======================================================================
    # summaries
    # ======================================================================
    def _plan_summary(self, state: DialogueState) -> str:
        s = state.slots
        if state.missing(PLAN_SLOTS):
            return "No complete plan yet."
        lines = ["Plan summary:",
                 f"  Goal    : {self._vt(state, 'goal_type', s['goal_type'])}"
                 + (f" (target {inr_short(s['target_amount'])})" if s["target_amount"] else ""),
                 f"  Horizon : {format_horizon(s['horizon_months'])}",
                 f"  Monthly : {inr(s['monthly_amount'])}"]
        if state.projection:
            for sc in state.projection["scenarios"]:
                lines.append(f"  {sc['label']}: {inr(sc['corpus'])} at {sc['rate']:.1f}% (sample)")
        return "\n".join(lines)

    def _closing_summary(self, state: DialogueState) -> str:
        lines = ["Thanks for using the SIP Goal Planning Assistant. Here's a summary of this session:"]
        if not state.missing(PLAN_SLOTS):
            if state.projection is None:
                self._compute_projection(state)
            lines.append(self._plan_summary(state))
        if state.completed_actions:
            lines.append("Confirmed actions (as reported by the SIP service):")
            lines += [f"  - turn {a['turn']}: {a['summary']}" for a in state.completed_actions]
            lines.append("Current records:")
            for sip_id in dict.fromkeys(a["sip_id"] for a in state.completed_actions):
                try:
                    sip = self.sips.get_sip(sip_id)
                    lines.append(f"  - {T.sip_line(sip, self.catalog.get(sip['fund_id'])['name'])}")
                except NotFoundError:
                    lines.append(f"  - {sip_id}: record not found")
        if state.pending_action:
            lines.append("  Note: the last request was NOT submitted because it was never confirmed.")
        if len(lines) == 1:
            lines.append("  Nothing was planned or submitted.")
        lines.append("Goodbye!")
        return "\n".join(lines)
