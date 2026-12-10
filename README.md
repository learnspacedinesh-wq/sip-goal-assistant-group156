# SIP Goal Planning Assistant (Group 156)

**Course:** Conversational AI (S1-26_AIMLCZG521), BITS Pilani WILP. **Assignment 1, Phase I: Core Implementation**
**Allocated project (Appendix A, #156):** *SIP goal planning assistant.* Collect goal, horizon and monthly amount, project the corpus using sample return rates, and set up or modify a mock SIP after confirmation.

A task-oriented conversational assistant. It runs fully offline, with no API keys. It uses synthetic data and mock back-end services.

```text
You: I want to save 25 lakh for my daughter's education in 12 years, I can invest 8000 a month
Assistant: Projection for Child's education: ₹8,000/month for 12 years (total invested ₹11,52,000)
  Scenario         Rate     Projected corpus      Today value*
  Conservative     7.0%           ₹18,08,046         ₹8,98,543
  Moderate        10.0%           ₹22,29,932        ₹11,08,208
  Aggressive      12.0%           ₹25,78,017        ₹12,81,196
Target ₹25 lakh: reached only in the Aggressive scenario.
At 10.0% you would need about ₹8,969/month, or about 12 years 10 months at ₹8,000/month.
...
Would you like me to set up this SIP? (yes / no) - you can also change any detail first.
```

## What it does (mapped to the assignment requirements)

| Requirement | How it is met | Where |
|---|---|---|
| Understand goal, several details in one message | Preprocessing + ordered regex entity extraction with span masking; hybrid intent classifier | `sip_assistant/nlu/` |
| Track state across turns | `DialogueState` frame + `awaiting` context fed back into NLU ("20" after "how many years?" = 240 months) | `dialogue/state.py` |
| Ask and validate | Targeted question per missing slot; every value checked against `data/rules.json` and the mock catalog | `dialogue/validators.py`, `manager.py` |
| Apply corrections | `DEPENDENCIES` table invalidates projection / fund check / pending action; values are re-checked on the same turn | `dialogue/state.py` |
| Mock services: lookup + write | Fund catalog + investor lookups (read), SIP create/modify (write) with audit log | `sip_assistant/services/` |
| Confirm before change, report the real result | `pending_action` runs only on an explicit "yes"; the reply shows the SIP ID returned by the service | `manager.py::_execute` |
| Handle failures | Unknown ID, KYC pending, suspended fund, ambiguous fund/number/SIP, simulated outage + retry, out-of-scope | scenarios N1-N10 |
| Close with a summary | "bye" gives a plan summary plus confirmed actions, re-read from the store | `manager.py::_closing_summary` |

## Quick start

```bash
# 1. create an environment (Python >= 3.10)
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. chat in the terminal
python -m sip_assistant --reset-data          # --debug shows intent/entities/action per turn

# 3. or start the web UI + REST API
python app.py                                  # open http://127.0.0.1:5000

# 4. tests and evaluation
python -m pytest                               # 80 tests (unit + 15 end-to-end scenarios)
python -m evaluation.run_eval                  # metrics -> results/, figures -> docs/figures/
python -m evaluation.threshold_cv              # 5-fold CV used to pick the intent threshold
python -m scripts.export_transcripts           # real transcripts -> docs/transcripts/
python -m scripts.make_diagrams                # architecture diagrams -> docs/figures/
```

**BITS Prayogshala:** open `demo_prayogshala.ipynb` in the repository root and run the cells in order (install, tests, evaluation, scripted use case, store verification, interactive chat). The CLI also works in the Prayogshala terminal: `python -m sip_assistant --debug`.

CLI commands: `/state` (dump the dialogue state), `/debug` (toggle NLU details), `/reset`, `/quit`.

REST API:

| Method | Path | Body / result |
|---|---|---|
| POST | `/api/chat` | `{"session_id": "...", "message": "..."}` returns reply, intent, confidence, entities, action, latency, state |
| GET | `/api/state/<session_id>` | full dialogue state |
| POST | `/api/reset` | `{"session_id": "..."}` |
| GET | `/api/health` | `{"status": "ok"}` |

## Things to try

| Say | Shows |
|---|---|
| `Plan for retirement` then `20`, then `15k` | multi-turn slot filling; bare numbers resolved from context |
| `make it 15 years instead` | correction, then recomputed projection |
| `yes` then `moderate` then `nifty` then `make it 3 years instead` | fund re-check: an index fund needs at least 5 years |
| `index` | ambiguous fund: asks which of 2 |
| `INV1003` | KYC pending, so registration is blocked |
| `small cap` | suspended fund: alternatives offered |
| `15` at the confirmation step | ambiguous number: "15 years or the 15th?" |
| `I want to increase my SIP`, then `INV1002` | ambiguous SIP: lists 2 and asks which |
| `Are returns guaranteed?` | FAQ answer with citation [KB-03], then resumes |
| `Which stock should I buy?` | out-of-scope refusal |
| set `SIP_MOCK_FAILURE=once`, confirm, then `retry` | simulated outage: says NOT registered; the retry succeeds |

Synthetic IDs: investors `INV1001` (verified), `INV1002` (verified, owns SIP100045 and SIP100046), `INV1003` (KYC pending), `INV1004` (verified).

## Repository structure

```text
sip_assistant/
  nlu/            preprocess.py, intent.py, entities.py, retriever.py       (Member 1)
  dialogue/       state.py, validators.py, manager.py                       (Member 2)
  engine/         projection.py                                             (Member 3)
  services/       fund_catalog.py, investor_service.py, sip_service.py      (Member 3)
  response/       templates.py, formatter.py                                (Member 4)
  assistant.py, session_store.py, __main__.py (CLI), config.py              (Member 4)
app.py, templates/, static/        Flask web UI + REST API                  (Member 4)
data/            synthetic funds, investors, rules, sample returns, KB, seed SIPs, NLU data
evaluation/      scenarios.py (single source of test scenarios), run_eval.py, threshold_cv.py
tests/           pytest: projection, NLU, state, services, API, end-to-end scenarios
scripts/         export_transcripts.py, make_diagrams.py
docs/            figures/, transcripts/, screenshots/
results/         eval_results.json, scenario_results.json, threshold_cv.json
runtime/         (git-ignored) sip_store.json, sip_audit.jsonl, sessions/, logs/
```

## Key results (`python -m evaluation.run_eval`, SIP_TODAY=2026-12-09)

| Metric | Value |
|---|---|
| Scenario tests passed (5 repeats each) | 15 / 15 (all 5 use cases) |
| Intent accuracy / macro-F1 (held-out, n = 52) | 0.885 / 0.928 |
| Slot extraction F1 (18 utterances, 41 slots) | 1.000 (small, optimistic set; see report limitations) |
| Projection error vs. month-by-month simulation | max relative error 1.2e-14 (500 random cases) |
| Success claims backed by a store record | 3 / 3, with 0 false success claims |
| Per-turn latency p50 / p95 (CPU) | ~1.7 ms / ~2.5 ms |

## Configuration

Copy `.env.example` to `.env`. No secrets are required. Useful variables: `SIP_TODAY` (fixed reference date), `SIP_MOCK_FAILURE` (`none`/`once`/`always`), `SIP_INTENT_THRESHOLD`, `SIP_RUNTIME_DIR`.

## Team (Group 156)

| Member | Registration No. | Module owned |
|---|---|---|
| Member 1: *name* | *reg no* | NLU: preprocessing, intent classifier, entity extraction, FAQ retriever |
| Member 2: *name* | *reg no* | Dialogue state, dependency-based corrections, validation, dialogue policy |
| Member 3: *name* | *reg no* | Projection engine and mock services (catalog, investor, SIP write + failure injection) |
| Member 4: *name* | *reg no* | Response generation, CLI / web / API, session persistence, tests and evaluation |

See [CONTRIBUTIONS.md](CONTRIBUTIONS.md) for the detailed file/function ownership.

## Phase I tag

```bash
git tag -a assignment-1 -m "Phase I submission"
git push origin assignment-1
```

## Disclaimer and AI assistance

All funds ("Kaveri Mutual Fund"), investors and SIP records are **synthetic**. Return rates are sample assumptions, not advice or guarantees. No real credentials or personal data are used. AI assistance (Claude) was used during development. This is disclosed in the report, and every member has reviewed, run and can explain the module they own.
