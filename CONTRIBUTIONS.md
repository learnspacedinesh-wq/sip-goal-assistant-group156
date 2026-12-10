# Member-owned implementation (D5), Group 156

Each member owns one technical module end to end: code, unit tests, and the explanation and run in the video.
The commit links are filled in from the GitHub history after pushing.

| Member | Module | Files | Key classes / functions | Tests owned |
|---|---|---|---|---|
| Phani | **NLU**: preprocessing, intent, entities, retrieval | `sip_assistant/nlu/preprocess.py`, `intent.py`, `entities.py`, `retriever.py`, `nlu/__init__.py`, `data/nlu/intent_train.json`, `data/eval/*.json`, `data/faq.json`, `evaluation/threshold_cv.py` | `normalise()`, `IntentClassifier.predict()`, `EntityExtractor.extract()`, `EntityExtractor._amount_role()`, `FAQRetriever.search()`, `NLUPipeline.parse()` | `tests/test_nlu.py` |
| Narendra | **Dialogue state and policy**: state tracking, corrections, validation, confirmation | `sip_assistant/dialogue/state.py`, `validators.py`, `manager.py`, `data/rules.json` | `DialogueState.set_slot()`, `DEPENDENCIES`, `SlotValidator.validate()`, `DialogueManager.handle()`, `_dispatch()`, `_apply_entities()`, `_interpret_bare_number()`, `_resolve_clarification()`, `_next()`, `_next_setup()`, `_next_modify()` | `tests/test_state.py` |
| Murali | **Projection engine and mock services** (lookup + write) | `sip_assistant/engine/projection.py`, `sip_assistant/services/*.py`, `data/funds.json`, `investors.json`, `return_assumptions.json`, `seed_sips.json` | `sip_future_value()`, `required_monthly()`, `months_to_reach()`, `project()`, `FundCatalogService.suggest()` / `check_suitability()`, `InvestorService.lookup()`, `SIPService.create_sip()` / `modify_sip()` / `first_debit_date()`, failure injection | `tests/test_projection.py`, `tests/test_services.py` |
| Dinesh | **Interfaces, response generation, persistence and evaluation** | `sip_assistant/response/*.py`, `assistant.py`, `session_store.py`, `__main__.py`, `app.py`, `templates/`, `static/`, `evaluation/scenarios.py`, `evaluation/run_eval.py`, `scripts/*.py`, `demo_prayogshala.ipynb` | `projection_text()`, `create_confirmation()`, `inr()`, `SIPAssistant.respond()`, `SessionStore.save()` / `log_turn()`, Flask `/api/chat`, `run_scenario()`, `eval_*()` | `tests/test_scenarios.py`, `tests/test_api.py` |

## Technical challenge and resolution per member

**Phani (NLU).** One number could be claimed by two slots. In "buy a house by 2036, target 40L", "2036" was first read as a monthly amount. In "on the 5th" the 5 could become ₹5. And "can you guarantee 25 percent" became a 25-year horizon.
*Resolution:* extraction runs in a fixed order (IDs, horizon, debit day, choice, fund, amounts, keywords). Every match is **masked** so later extractors cannot reuse it, and percentages are masked first. A second bug: "the second one" was turned into "the second 1" by number-word conversion. Now "one" is converted only when a unit follows. The intent threshold was picked by 5-fold CV on the training set (`threshold_cv.py`), so the test set was never used for tuning.

**Narendra (Dialogue state and policy).** If the user changed the horizon from 20 years to 3 years *after* choosing an equity index fund, the old fund and projection stayed in the state. The bot could then have asked for confirmation of an unsuitable SIP.
*Resolution:* an explicit `DEPENDENCIES` table in `state.py`. `set_slot()` clears every derived result (projection, fund check, investor check, pending action), and the policy re-checks the fund on the same turn and re-offers suitable funds (scenario UC3). A related issue was unit-less numbers ("make it 15"). They are resolved from the `awaiting` slot, then from the last changed slot. If several slots are still possible, the bot asks a clarification question (scenario N7).

**Murali (Engine and services).** The write service must never report success for something it did not store. It also must not trust the dialogue layer's validation.
*Resolution:* `SIPService` re-validates amount and debit day, and writes atomically (temp file + rename). It appends every call to an audit log and has failure injection (`SIP_MOCK_FAILURE=once`). On an outage, nothing is written and the bot says "NOT registered" (scenario N6). The closed-form future value is checked against a month-by-month simulation (max relative error 1.2e-14). The first-debit date also handles month and year rollover.

**Dinesh (Interfaces, response, evaluation).** Results had to be reproducible on any machine. Dates like "by 2036" and first-debit dates depend on today, and runs used to share one SIP store, so the generated IDs changed between runs. ₹ also crashed the Windows console.
*Resolution:* a fixed reference date (`SIP_TODAY`) and an isolated temporary store for each scenario. One scenario file is shared by pytest and the evaluation, so the report table comes from exactly what is tested. The CLI reconfigures stdout to UTF-8. Every reply number comes from a template argument, and the evaluation checks that every "Done" claim matches a store record.
