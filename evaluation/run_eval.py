"""Evaluation harness (Member 4, metrics designed with all members).

    python -m evaluation.run_eval            # writes results/ and docs/figures/

Metrics and why they were chosen (see report, Section 8):
  M1 Intent accuracy + macro-F1 (held-out set)   - routing errors break whole dialogues
  M2 Slot precision / recall / F1 (labelled set)  - every task depends on extracted values
  M3 Task success rate over scripted scenarios   - the end-to-end goal of the assistant
  M4 Action-claim faithfulness                    - the assistant must never claim an action
                                                    the mock service did not perform
  M5 Projection numerical error vs. simulation    - financial figures must be exact
  M6 Per-turn latency p50 / p95 (5 repeats)       - interactive use needs fast turns
"""
from __future__ import annotations

import json
import os
import platform
import random
import re
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("SIP_TODAY", "2026-12-09")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import sklearn  # noqa: E402
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score  # noqa: E402

from sip_assistant import config  # noqa: E402
from sip_assistant.engine import sip_future_value  # noqa: E402
from sip_assistant.nlu import EntityExtractor, ExtractionContext, IntentClassifier, normalise  # noqa: E402
from sip_assistant.services import FundCatalogService  # noqa: E402

from .scenarios import SCENARIOS, run_scenario  # noqa: E402

ROOT = config.ROOT_DIR
RESULTS = ROOT / "results"
FIGS = ROOT / "docs" / "figures"
REPEATS = 5

# reference palette (validated categorical slots 1-2), recessive greys for axes
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"


def style_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.yaxis.label.set_color(MUTED)
    ax.xaxis.label.set_color(MUTED)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------------------
def eval_intents():
    data = json.loads((config.DATA_DIR / "eval" / "intent_test.json").read_text(encoding="utf-8"))["examples"]
    texts, gold = [normalise(t).norm for t, _ in data], [y for _, y in data]
    hybrid = IntentClassifier()
    pred = [hybrid.predict(t).intent for t in texts]
    # ablation: model only (no rule stage, no confidence threshold)
    model_only = [hybrid.model.predict([t])[0] for t in texts]
    labels = sorted(set(gold))
    report = classification_report(gold, pred, labels=labels, output_dict=True, zero_division=0)
    errors = [{"text": t, "gold": g, "pred": p} for (t, _), g, p in zip(data, gold, pred) if g != p]
    # an 'unknown' prediction is a *safe* failure: the manager asks/retrieves instead of acting
    safe = sum(1 for e in errors if e["pred"] == "unknown")
    cm = confusion_matrix(gold, pred, labels=labels + ["unknown"])
    return {
        "n": len(data),
        "accuracy": accuracy_score(gold, pred),
        "macro_f1": f1_score(gold, pred, labels=labels, average="macro", zero_division=0),
        "model_only_accuracy": accuracy_score(gold, model_only),
        "model_only_macro_f1": f1_score(gold, model_only, labels=labels, average="macro", zero_division=0),
        "unsafe_errors": len(errors) - safe,
        "safe_unknown_errors": safe,
        "per_class_f1": {k: round(v["f1-score"], 3) for k, v in report.items() if k in labels},
        "errors": errors,
    }, cm, labels + ["unknown"]


def eval_slots():
    cases = json.loads((config.DATA_DIR / "eval" / "entity_test.json").read_text(encoding="utf-8"))["examples"]
    ext = EntityExtractor(FundCatalogService().aliases())
    ctx = ExtractionContext(today=config.today())
    tp = fp = fn = exact = 0
    per_slot: dict[str, list[int]] = {}
    for c in cases:
        got = {k: v for k, v in ext.extract(normalise(c["text"]).norm, ctx).slots.items()}
        exp = c["expected"]
        ok_all = True
        for k, v in exp.items():
            per_slot.setdefault(k, [0, 0])
            per_slot[k][1] += 1
            if got.get(k) == v:
                tp += 1
                per_slot[k][0] += 1
            else:
                fn += 1
                ok_all = False
                if k in got:
                    fp += 1
        extra = [k for k in got if k not in exp]
        fp += len(extra)
        ok_all = ok_all and not extra
        exact += ok_all
    p, r = tp / (tp + fp) if tp + fp else 0, tp / (tp + fn) if tp + fn else 0
    return {"n_utterances": len(cases), "n_slots": tp + fn, "precision": p, "recall": r,
            "f1": 2 * p * r / (p + r) if p + r else 0, "exact_match": exact / len(cases),
            "per_slot_accuracy": {k: round(a / n, 3) for k, (a, n) in sorted(per_slot.items())}}


def eval_projection(n=500, seed=config.RANDOM_SEED):
    rng = random.Random(seed)
    worst = 0.0
    for _ in range(n):
        p, rate, months = rng.randint(500, 200000), rng.choice([6.5, 7, 9, 10, 10.5, 11, 12, 13.5]), rng.randint(6, 480)
        i, bal = rate / 1200, 0.0
        for _ in range(months):
            bal = (bal + p) * (1 + i)
        worst = max(worst, abs(sip_future_value(p, rate, months) - bal) / bal)
    return {"cases": n, "max_relative_error": worst}


def eval_scenarios():
    rows, latencies, success_claims, backed_claims, false_claims = [], [], 0, 0, 0
    for sc in SCENARIOS:
        passes = []
        for rep in range(REPEATS):
            run = run_scenario(sc)
            passed, actual = sc.check(run)
            passes.append(passed)
            latencies += [r.latency_ms for r in run.replies]
            if rep == 0:
                first_run, first_actual = run, actual
                for r in run.replies:
                    if r.text.startswith("Done - the SIP service"):
                        success_claims += 1
                        m = re.search(r"(SIP\d{6})", r.text)
                        ok_action = r.action in ("tool:create_sip", "tool:modify_sip")
                        try:
                            run.sips.get_sip(m.group(1))
                            backed_claims += ok_action
                        except Exception:
                            pass
                        false_claims += not ok_action
        rows.append({"id": sc.sid, "title": sc.title, "category": sc.category, "turns": len(sc.turns),
                     "input": " | ".join(sc.turns), "expected": sc.expected, "actual": first_actual,
                     "result": "PASS" if all(passes) else "FAIL", "passes": f"{sum(passes)}/{REPEATS}",
                     "transcript": [{"user": t, "bot": r.text, "action": r.action, "intent": r.intent}
                                    for t, r in zip(sc.turns, first_run.replies)]})
    lat = sorted(latencies)
    return rows, {
        "scenarios": len(rows), "passed": sum(r["result"] == "PASS" for r in rows),
        "use_case_success": sum(r["result"] == "PASS" for r in rows if r["category"] == "use-case"),
        "success_claims": success_claims, "claims_backed_by_store": backed_claims, "false_success_claims": false_claims,
        "latency_ms": {"turns_measured": len(lat), "p50": statistics.median(lat),
                       "p95": lat[int(0.95 * (len(lat) - 1))], "max": lat[-1], "mean": statistics.mean(lat)},
    }, latencies


# ---------------------------------------------------------------------------
def fig_confusion(cm, labels):
    fig, ax = plt.subplots(figsize=(7.2, 6))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right", fontsize=8, color=INK)
    ax.set_yticks(range(len(labels)), labels, fontsize=8, color=INK)
    for i in range(len(labels)):
        for j in range(len(labels)):
            if cm[i, j]:
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=8,
                        color="white" if cm[i, j] > cm.max() / 2 else INK)
    ax.set_xlabel("Predicted intent", color=MUTED)
    ax.set_ylabel("Gold intent", color=MUTED)
    ax.set_title("Intent confusion matrix (held-out set, n=52)", fontsize=11, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(FIGS / "fig_intent_confusion.png", dpi=180)
    plt.close(fig)


def fig_per_class(per_class):
    items = sorted(per_class.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(7, 4.2))
    y = np.arange(len(items))
    ax.barh(y, [v for _, v in items], height=0.6, color=BLUE)
    ax.set_yticks(y, [k for k, _ in items], fontsize=9, color=INK)
    for yi, (_, v) in zip(y, items):
        ax.text(v + 0.01, yi, f"{v:.2f}", va="center", fontsize=8, color=INK)
    ax.set_xlim(0, 1.1)
    ax.set_xlabel("F1 score")
    ax.set_title("Per-intent F1 on the held-out set", fontsize=11, color=INK, loc="left")
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGS / "fig_intent_f1.png", dpi=180)
    plt.close(fig)


def fig_latency(latencies, lat_stats):
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.hist(latencies, bins=30, color=BLUE, edgecolor="white", linewidth=1)
    for v, name in ((lat_stats["p50"], "p50"), (lat_stats["p95"], "p95")):
        ax.axvline(v, color=INK, linewidth=1, linestyle="--")
        ax.text(v, ax.get_ylim()[1] * 0.92, f" {name} = {v:.1f} ms", fontsize=8, color=INK)
    ax.set_xlabel("Per-turn latency (ms), all scenario turns x 5 repeats")
    ax.set_ylabel("Turns")
    ax.set_title("Turn latency distribution", fontsize=11, color=INK, loc="left")
    style_axes(ax)
    ax.grid(axis="y", color=GRID)
    fig.tight_layout()
    fig.savefig(FIGS / "fig_latency.png", dpi=180)
    plt.close(fig)


def fig_ablation(intents):
    names = ["Model only", "Rules + model\n(+ threshold)"]
    fig, ax = plt.subplots(figsize=(6, 3.3))
    acc = [intents["model_only_accuracy"], intents["accuracy"]]
    f1 = [intents["model_only_macro_f1"], intents["macro_f1"]]
    y = np.arange(2)
    ax.barh(y + 0.17, acc, height=0.32, color=BLUE, label="Accuracy")
    ax.barh(y - 0.17, f1, height=0.32, color=ORANGE, label="Macro-F1")
    for yi, a, f in zip(y, acc, f1):
        ax.text(a + 0.01, yi + 0.17, f"{a:.3f}", va="center", fontsize=8, color=INK)
        ax.text(f + 0.01, yi - 0.17, f"{f:.3f}", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, names, fontsize=9, color=INK)
    ax.set_xlim(0, 1.12)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    ax.set_title("Intent classifier ablation (held-out set)", fontsize=11, color=INK, loc="left")
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGS / "fig_intent_ablation.png", dpi=180)
    plt.close(fig)


def environment():
    import importlib.metadata
    return {"python": platform.python_version(), "platform": platform.platform(), "scikit_learn": sklearn.__version__,
            "numpy": np.__version__, "matplotlib": matplotlib.__version__, "flask": importlib.metadata.version("flask"),
            "random_seed": config.RANDOM_SEED, "intent_threshold": config.INTENT_CONFIDENCE_THRESHOLD,
            "faq_min_score": config.FAQ_MIN_SCORE, "reference_date": config.today().isoformat(),
            "repeats": REPEATS, "model": "TF-IDF(word 1-2g + char_wb 2-4g) + LogisticRegression(C=10)",
            "quantization": "n/a (classical ML, CPU)", "batch_size": "1 (one utterance per turn)"}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    RESULTS.mkdir(exist_ok=True)
    FIGS.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    IntentClassifier()
    train_ms = (time.perf_counter() - t0) * 1000

    intents, cm, cm_labels = eval_intents()
    slots = eval_slots()
    proj = eval_projection()
    rows, scen, latencies = eval_scenarios()

    fig_confusion(cm, cm_labels)
    fig_per_class(intents["per_class_f1"])
    fig_latency(latencies, scen["latency_ms"])
    fig_ablation(intents)

    results = {"environment": environment(), "intent_model_train_ms": train_ms, "intents": intents,
               "slots": slots, "projection": proj, "scenarios": scen}
    (RESULTS / "eval_results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    (RESULTS / "scenario_results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Intent accuracy      : {intents['accuracy']:.3f}  macro-F1 {intents['macro_f1']:.3f}  "
          f"(model only {intents['model_only_accuracy']:.3f} / {intents['model_only_macro_f1']:.3f})")
    print(f"  errors             : {len(intents['errors'])} ({intents['safe_unknown_errors']} safe 'unknown')")
    print(f"Slot extraction      : P {slots['precision']:.3f}  R {slots['recall']:.3f}  F1 {slots['f1']:.3f}  "
          f"exact {slots['exact_match']:.3f}")
    print(f"Projection max error : {proj['max_relative_error']:.2e} over {proj['cases']} random cases")
    print(f"Scenarios            : {scen['passed']}/{scen['scenarios']} passed x{REPEATS} repeats "
          f"(use cases {scen['use_case_success']}/5)")
    print(f"Action faithfulness  : {scen['claims_backed_by_store']}/{scen['success_claims']} success claims backed "
          f"by store, {scen['false_success_claims']} false claims")
    lat = scen["latency_ms"]
    print(f"Latency per turn     : p50 {lat['p50']:.2f} ms  p95 {lat['p95']:.2f} ms  max {lat['max']:.2f} ms "
          f"({lat['turns_measured']} turns)")
    print(f"Intent model training: {train_ms:.0f} ms")
    for r in rows:
        print(f"  {r['result']} {r['id']:4} {r['passes']}  {r['title']}")


if __name__ == "__main__":
    main()
