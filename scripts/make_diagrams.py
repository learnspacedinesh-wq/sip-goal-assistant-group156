"""Draw the architecture / workflow diagrams used in the report (all members).

    python -m scripts.make_diagrams     ->  docs/figures/fig_*.png

Diagrams are generated from code so they can be regenerated whenever the
architecture changes (keeps report and implementation consistent).
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from sip_assistant import config  # noqa: E402

OUT = config.ROOT_DIR / "docs" / "figures"
INK, MUTED, EDGE = "#191919", "#555555", "#8a96a3"
# light tints of the reference categorical slots 1-4: one per team member
M1, M2, M3, M4 = "#d6e7fa", "#fde0d1", "#ccf1e9", "#fcedc7"
NEUTRAL = "#eef1f4"


def box(ax, x, y, w, h, title, body="", fill=NEUTRAL, fs=9, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fill, ec=EDGE, lw=1))
    if body:
        ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=fs,
                fontweight="bold" if bold else "normal", color=INK)
        ax.text(x + w / 2, y + h - 0.46, body, ha="center", va="top", fontsize=fs - 1.5, color=MUTED,
                linespacing=1.35)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=fs,
                fontweight="bold" if bold else "normal", color=INK)


def arrow(ax, x1, y1, x2, y2, text="", rad=0.0, fs=7.5, color="#4a5560", style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=11, lw=1.1,
                                 color=color, connectionstyle=f"arc3,rad={rad}", linestyle=ls))
    if text:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2, text, fontsize=fs, color=MUTED, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=0.6))


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def legend_members(ax, x, y):
    for i, (fill, label) in enumerate([(M1, "Member 1 - NLU"), (M2, "Member 2 - Dialogue state & policy"),
                                       (M3, "Member 3 - Projection engine & mock services"),
                                       (M4, "Member 4 - Interfaces, response, persistence, evaluation")]):
        ax.add_patch(FancyBboxPatch((x, y - i * 0.32), 0.3, 0.2, boxstyle="round,pad=0.01", fc=fill, ec=EDGE))
        ax.text(x + 0.42, y - i * 0.32 + 0.1, label, fontsize=7.5, va="center", color=INK)


# ---------------------------------------------------------------------------
def fig_architecture():
    fig, ax = canvas(13, 9.8)
    ax.text(0.2, 9.65, "High-level architecture (colour = owning team member)",
            fontsize=12, fontweight="bold", color=INK, va="top")
    legend_members(ax, 8.3, 9.55)

    box(ax, 0.4, 7.35, 3.6, 1.05, "CLI", "python -m sip_assistant\n/state  /debug  /reset", M4)
    box(ax, 4.4, 7.35, 3.6, 1.05, "Web chat UI + REST API", "app.py (Flask)\nPOST /api/chat   GET /api/state", M4)
    box(ax, 8.4, 7.35, 4.2, 1.05, "Tests & evaluation", "pytest (80 tests), run_eval.py\n15 scripted scenarios x 5", M4)
    box(ax, 0.4, 5.95, 12.2, 0.95, "SIPAssistant facade  (assistant.py)  +  SessionStore (session_store.py)",
        "respond(text) -> AssistantReply   |   times each turn, persists state JSON, appends JSONL turn log", M4)
    box(ax, 0.4, 2.95, 3.9, 2.55, "NLU pipeline  (nlu/)",
        "preprocess: ₹, lakh/crore, 5k, number\nwords, spelling correction\nintent: rules -> TF-IDF + LogReg\n"
        "(threshold 0.20 -> 'unknown')\nentities: ordered regex + masking\nretriever: TF-IDF over KB (cited)", M1)
    box(ax, 4.6, 2.95, 4.1, 2.55, "Dialogue manager  (dialogue/)",
        "state: slots, task, awaiting,\npending_action, corrections log\nDEPENDENCIES table -> invalidation\n"
        "validators: rules.json\nmanager: confirm gate, clarify,\nside questions, slot filling, next act", M2)
    box(ax, 9.0, 2.95, 3.6, 2.55, "Response generation  (response/)",
        "templates: grounded text -\nonly values passed in appear\nformatter: ₹12,34,567,\nlakh / crore, ordinals\n"
        "citations [KB-xx]\ndisclaimer on projections", M4)
    box(ax, 0.4, 1.05, 2.9, 1.35, "Projection engine", "FV annuity-due,\nrequired P, months to\ntarget, inflation", M3)
    box(ax, 3.5, 1.05, 2.9, 1.35, "Fund catalog service", "LOOKUP: get / suggest\nsuitability rules\n(read-only)", M3)
    box(ax, 6.6, 1.05, 2.6, 1.35, "Investor service", "LOOKUP: investor,\nKYC + mandate\n(read-only)", M3)
    box(ax, 9.4, 1.05, 3.2, 1.35, "SIP service", "WRITE: create / modify\nre-validates, audit log,\nfailure injection", M3)
    box(ax, 0.4, 0.15, 12.2, 0.6, "data/*.json  (synthetic funds, investors, rules, sample return rates, KB)     |     "
        "runtime/  (sip_store.json, sip_audit.jsonl, sessions/*.json, logs/*.jsonl)", "", NEUTRAL, fs=8, bold=False)

    arrow(ax, 2.2, 7.35, 2.2, 6.9, "user text")
    arrow(ax, 6.2, 7.35, 6.2, 6.9, "JSON")
    arrow(ax, 10.5, 7.35, 10.5, 6.9, "scripted turns")
    arrow(ax, 2.3, 5.95, 2.3, 5.5, "raw text")
    arrow(ax, 6.6, 5.95, 6.6, 5.5, "DialogueState")
    arrow(ax, 4.3, 4.2, 4.6, 4.2)
    ax.text(4.45, 4.45, "NLUResult", fontsize=7, color=MUTED, ha="center")
    arrow(ax, 8.7, 4.2, 9.0, 4.2)
    ax.text(8.85, 4.45, "values", fontsize=7, color=MUTED, ha="center")
    arrow(ax, 10.8, 5.5, 10.8, 5.95, "reply text")
    arrow(ax, 5.0, 2.95, 1.85, 2.4, "project()", rad=0.1)
    arrow(ax, 5.8, 2.95, 4.95, 2.4, "suggest/check")
    arrow(ax, 7.2, 2.95, 7.9, 2.4, "lookup")
    arrow(ax, 8.2, 2.95, 11.0, 2.4, "create/modify\n(after 'yes')", rad=-0.1)
    arrow(ax, 4.95, 1.05, 4.95, 0.75)
    arrow(ax, 7.9, 1.05, 7.9, 0.75)
    arrow(ax, 11.0, 1.05, 11.0, 0.75)
    fig.savefig(OUT / "fig_architecture.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_pipeline():
    fig, ax = canvas(13, 3.7)
    ax.text(0.2, 3.6, "User-to-response pipeline for one turn (DialogueManager.handle)",
            fontsize=12, fontweight="bold", color=INK, va="top")
    steps = [
        ("1  Preprocess", "₹ / Rs -> rs\n1,50,000 -> 150000\n5k, 25L, 2cr\nnumber words,\nspelling", M1),
        ("2  Intent", "rules (yes/no/\nrestart/bye...)\nthen TF-IDF +\nLogReg, p<0.20\n-> unknown", M1),
        ("3  Entities", "IDs, horizon, day,\nchoice, fund,\namounts (role),\ngoal, risk,\nbare numbers", M1),
        ("4  Policy gates", "global moves,\nconfirm gate,\nclarification,\nFAQ / out-of-scope", M2),
        ("5  Slot update", "validate -> set_slot\ncorrection ack\ninvalidate\ndependents", M2),
        ("6  Next action", "ask missing slot\nproject / suggest\nlookup investor\nask to confirm\nexecute (write)", M2),
        ("7  Respond", "templates with\nservice values,\ncitations; save\nstate + log turn", M4),
    ]
    w, gap, x = 1.62, 0.17, 0.3
    for i, (t, b, c) in enumerate(steps):
        box(ax, x, 1.0, w, 1.95, t, b, c, fs=9)
        if i < len(steps) - 1:
            arrow(ax, x + w, 1.95, x + w + gap, 1.95)
        x += w + gap
    ax.text(0.3, 0.55, "Tools called in step 6: projection engine (compute), fund catalog + investor service "
            "(lookups), SIP service (write, only after explicit 'yes'). Every reply number comes from these results.",
            fontsize=8.5, color=MUTED)
    ax.text(0.3, 0.2, "Context feeds back: the 'awaiting' field from the previous turn is passed to step 3, so '20' "
            "after 'In how many years...?' becomes 240 months.", fontsize=8.5, color=MUTED)
    fig.savefig(OUT / "fig_pipeline.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_state_machine():
    fig, ax = canvas(13, 8.3)
    ax.text(0.2, 8.2, "Dialogue workflow (task states and transitions)", fontsize=12,
            fontweight="bold", color=INK, va="top")
    S = {}

    def node(key, x, y, w, h, title, body, fill):
        box(ax, x, y, w, h, title, body, fill, fs=9)
        S[key] = (x, y, w, h)

    node("start", 0.3, 5.3, 1.8, 1.1, "START", "greeting /\nfirst message", NEUTRAL)
    node("plan", 2.6, 5.0, 2.4, 1.7, "PLAN: collect", "goal_type\nhorizon_months\nmonthly_amount\n(+ target optional)", M2)
    node("proj", 5.5, 5.0, 2.3, 1.7, "PROJECTION", "3 scenarios or\nfund rate, gap\nanalysis, offer\n'set up SIP?'", M3)
    node("setup", 8.3, 5.0, 2.4, 1.7, "SETUP: collect", "risk_profile\nfund (catalog lookup)\nsip_day\ninvestor_id (KYC)", M2)
    node("confirm", 11.0, 5.0, 1.8, 1.7, "CONFIRM", "summary\nshown;\npending_action", M2)
    node("exec", 11.0, 2.6, 1.8, 1.5, "EXECUTE", "SIP service\nwrite", M3)
    node("done", 8.3, 2.6, 2.4, 1.5, "DONE", "real result +\nSIP ID from\nservice record", M4)
    node("modify", 4.5, 2.6, 3.0, 1.5, "MODIFY", "find SIP by ID / investor\n(choose if several) ->\nnew amount / date", M2)
    node("close", 0.3, 2.6, 2.4, 1.5, "CLOSE (bye)", "session summary:\nplan + confirmed\nactions", M4)
    node("side", 0.3, 0.6, 12.5, 0.95, "Side turns from any state (state is kept, then the pending question is re-asked)",
         "FAQ -> retrieval with [KB-xx] citation   |   out-of-scope -> refusal   |   help   |   'start over' -> reset   |   "
         "ambiguous number/fund -> clarification question", NEUTRAL)

    def c(key, side):
        x, y, w, h = S[key]
        return {"r": (x + w, y + h / 2), "l": (x, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}[side]

    arrow(ax, *c("start", "r"), *c("plan", "l"))
    arrow(ax, *c("plan", "r"), *c("proj", "l"), "all 3 slots")
    arrow(ax, *c("proj", "r"), *c("setup", "l"), "'yes' /\nset up")
    arrow(ax, *c("setup", "r"), *c("confirm", "l"), "all valid")
    arrow(ax, *c("confirm", "b"), *c("exec", "t"), "'yes'")
    arrow(ax, *c("exec", "l"), *c("done", "r"), "OK")
    ax.annotate("", xy=(12.4, 5.0), xytext=(12.4, 4.1),
                arrowprops=dict(arrowstyle="-|>", color="#b04a2a", lw=1.1, connectionstyle="arc3,rad=-0.5"))
    ax.text(12.85, 4.55, "outage:\nnot written,\n'retry'", fontsize=7, color="#b04a2a", va="center")
    arrow(ax, *c("done", "l"), *c("modify", "r"), "'make it\n10000'")
    arrow(ax, 6.0, 4.1, 10.9, 5.1, "confirm change", rad=-0.25)
    # corrections
    ax.annotate("", xy=(3.8, 6.7), xytext=(11.9, 6.7),
                arrowprops=dict(arrowstyle="-|>", color="#257de0", lw=1.2, connectionstyle="arc3,rad=0.12"))
    ax.text(7.6, 7.55, "correction ('make it 15 years') -> update slot, invalidate projection / fund check / "
            "pending action, re-validate, re-confirm", fontsize=8, color="#1f5fa8", ha="center")
    arrow(ax, 11.2, 5.0, 10.2, 5.0, "", rad=-0.9)
    ax.text(10.7, 4.25, "'no' -> nothing\nsubmitted, edit", fontsize=7.5, color=MUTED, ha="center")
    arrow(ax, *c("start", "b"), *c("close", "t"), "bye", ls="--")
    fig.savefig(OUT / "fig_state_machine.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_dependencies():
    from sip_assistant.dialogue.state import DEPENDENCIES
    fig, ax = canvas(11, 5.4)
    ax.text(0.2, 5.25, "Slot dependency table used to apply corrections (dialogue/state.py)",
            fontsize=12, fontweight="bold", color=INK, va="top")
    slots = list(DEPENDENCIES)
    derived = ["projection", "fund_check", "investor_check", "pending_action"]
    desc = {"projection": "recompute corpus", "fund_check": "re-check fund rules",
            "investor_check": "re-lookup investor / KYC", "pending_action": "re-confirm before write"}
    ys = {s: 4.55 - i * 0.55 for i, s in enumerate(slots)}
    yd = {d: 4.1 - i * 0.95 for i, d in enumerate(derived)}
    for s, y in ys.items():
        box(ax, 0.5, y - 0.2, 2.6, 0.4, s, "", M2, fs=8.5, bold=False)
    for d, y in yd.items():
        box(ax, 7.0, y - 0.3, 3.6, 0.6, f"{d}", "", M3 if d != "pending_action" else M4, fs=9)
        ax.text(8.8, y - 0.45, desc[d], fontsize=7.5, color=MUTED, ha="center", va="top")
    for s, deps in DEPENDENCIES.items():
        for d in deps:
            ax.add_patch(FancyArrowPatch((3.1, ys[s]), (7.0, yd[d]), arrowstyle="-|>", mutation_scale=9,
                                         lw=0.8, color="#7b8794", alpha=0.85))
    ax.text(0.5, 0.15, "When set_slot() changes a value, every derived result it points to is cleared; the policy "
            "recomputes or re-asks on the same turn.", fontsize=8.5, color=MUTED)
    fig.savefig(OUT / "fig_dependencies.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_dataflow():
    fig, ax = canvas(12, 4.8)
    ax.text(0.2, 4.65, "Data flow between files, services and the dialogue manager", fontsize=12,
            fontweight="bold", color=INK, va="top")
    box(ax, 0.3, 2.9, 2.6, 1.3, "Static synthetic data", "funds.json  investors.json\nrules.json\nreturn_assumptions.json\nfaq.json", NEUTRAL)
    box(ax, 0.3, 0.9, 2.6, 1.3, "NLU training data", "nlu/intent_train.json\n(eval/*.json are used only\nby evaluation, never to fit)", NEUTRAL)
    box(ax, 3.6, 2.9, 2.6, 1.3, "Read-only services", "FundCatalogService\nInvestorService\nFAQRetriever", M3)
    box(ax, 3.6, 0.9, 2.6, 1.3, "NLU models", "IntentClassifier\n(trained at start-up,\nseed 42, ~0.14 s)", M1)
    box(ax, 6.9, 1.9, 2.3, 1.5, "Dialogue\nmanager", "", M2)
    box(ax, 9.8, 2.9, 2.0, 1.3, "SIPService", "seed_sips.json ->\nruntime/sip_store.json\n+ sip_audit.jsonl", M3)
    box(ax, 9.8, 0.9, 2.0, 1.3, "SessionStore", "runtime/sessions/*.json\nruntime/logs/*.jsonl", M4)
    arrow(ax, 2.9, 3.55, 3.6, 3.55, "load")
    arrow(ax, 2.9, 1.55, 3.6, 1.55, "fit")
    arrow(ax, 6.2, 3.55, 6.9, 2.95, "records")
    arrow(ax, 6.2, 1.55, 6.9, 2.3, "intent")
    arrow(ax, 9.2, 2.95, 9.8, 3.4, "write")
    arrow(ax, 9.8, 3.7, 9.2, 3.2, "result")
    arrow(ax, 9.2, 2.3, 9.8, 1.55, "state, log")
    fig.savefig(OUT / "fig_dataflow.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fig_architecture()
    fig_pipeline()
    fig_state_machine()
    fig_dependencies()
    fig_dataflow()
    print("diagrams written to", OUT)


if __name__ == "__main__":
    main()
