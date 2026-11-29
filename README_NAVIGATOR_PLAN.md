# Autonomous Scheme Navigator — implementation, testing and debugging plan

**Review date:** 28 November 2026  
**Status:** First implementation slice completed on 29 November 2026; remaining milestones are a roadmap. See the progress record below.  
**Project:** JanSetu / जनसेतु  
**Purpose:** Bring the existing application into alignment with the supplied Autonomous Scheme Navigator Agent problem statement.

## Implementation progress — 29 November 2026

The first slice covers the profile/context repairs from M0 and basic session memory from M3:

- Common English, Hindi and Hinglish negations remove denied profile tags. Age corrections replace earlier ages; `years old` no longer implies senior status.
- Applicant and daughter ages are separate; common relative references do not overwrite applicant details.
- Web/CLI conversations retain profile details across discovery turns. `my profile` shows them; `reset profile` and New conversation clear active memory. Explicit denials remove prior occupation/need tags; additional positive tags accumulate.
- The web discovery form and chat share the recommendation service. Form submission replaces the session profile.
- Discovery shows match reasons, unknown basic fields, official source URLs, catalogue date and review flags, with an explicit potential-match qualification. MCP discovery exposes the same explanation metadata but remains stateless.
- Discovery clears stale selected-scheme context; ambiguous document/benefit follow-ups request a scheme selection.
- Added focused regressions for profile corrections, family details, session isolation, reset, form-to-chat continuity and bilingual explanations.

This is still tag-based ranking. Structured eligibility, location/income parsing, a verified state catalogue, application checklists and source refreshes are not implemented. The findings below describe the original review; the items above identify what has since changed. M0 remains open for Docker/cache and failure-path investigations.

### Validation of this slice

- Full suite: **130 passed**, including 28 new profile/conversation regression cases.
- Golden evaluation: **131/131 (100%)**. Testing caught and fixed a regression where lacking a bank account was interpreted as declining banking assistance.
- Separate holdout evaluation: **43/45 (95.6%)**, with the same two failures as the stored baseline: `ayushman card hospital list` chooses English instead of expected Hindi; `mujhe accident insurance chahiye` routes to the named accident-insurance scheme instead of discovery.
- Ruff on changed feature modules and `git diff --check`: passed.
- Browser smoke check: verified the new session hint, farmer → loan profile continuity, reasons/source links, reset confirmation and empty profile after reset. The loading overlay cleared. Live microphone recording and pointer-hover animation were not exercised in this pass.
- No policy verification, Docker acceptance run or complete eligibility-engine validation is implied by these results.

## 1. Recommendation

Evolve the existing Python application into a guided navigator. Keep Gradio, bilingual answers, offline speech, the curated knowledge base, and the shared CLI/MCP pipeline. Add a persistent session profile, a structured eligibility engine, a bounded planning loop, and an application workspace. A framework rewrite or a new fine-tuned model is not the first priority.

Build in this order:

1. Establish a reproducible baseline and fix profile extraction/context defects.
2. Introduce versioned scheme rules and source evidence.
3. Add profile collection and explainable eligibility screening.
4. Connect those pieces through a conversational navigator.
5. Add application steps, document checklists, and progress tracking.
6. Expand verified central/state coverage and introduce reviewed data refreshes.
7. Complete browser, speech, integration, offline, and deployment acceptance checks.

The first useful release should demonstrate the entire journey for a small, verified collection of schemes. Broad coverage follows after the same journey works reliably.

## 2. What was reviewed

The review covered the setup and architecture documentation, current UI and loading intro, configuration and CLI, scheme schema, profile matching, routing and conversation state, pipeline, bilingual answer formatting, retrieval/cache behavior, MCP tools, speech paths, doctor, evaluation code, regression suite, data extraction/curation workflow, and Docker configuration.

Key files:

| Area | Current implementation |
|---|---|
| Web app | `yojana_sahayak/demo.py`, `yojana_sahayak/ui.py` |
| User interaction | `agent/pipeline.py`, `agent/responder.py`, `agent/answer.py` |
| Discovery | `agent/discovery.py` |
| Scheme data | `kb.py`, `data/schemes_kb.json` |
| Search | `rag/retriever.py` |
| Other interfaces | `cli.py`, `mcp/server.py` |
| Speech | `asr/whisper.py`, `asr/rewrite.py`, `tts/speaker.py` |
| Reliability | `doctor.py`, `offline.py`, `tests/test_core.py`, `evaluate.py` |
| Data maintenance | `data_pipeline/`, `quality.py`, `data/curated/DATASET_CARD.md` |
| Packaging | `pyproject.toml`, `requirements.txt`, `Makefile`, `Dockerfile` |

This review inspected repository claims about scheme facts; it did **not** independently reverify government policy or portal contents. Source verification is an explicit implementation milestone.

## 3. Alignment with the problem statement

| Requirement | Current state | Work needed |
|---|---|---|
| Natural-language requirements | Hindi, Hinglish and English routing; vocabulary-based profile extraction | Negation, corrections, amounts, location, education, relationships and ambiguous inputs |
| Personalized recommendations | Audience/need ranking plus age and gender filters | Evaluate verified rules; preserve profile across turns; explain uncertainty |
| Central and state schemes | 25 curated schemes described as major central schemes | Explicit jurisdiction model and verified state pilot |
| Complete eligibility analysis | Basic metadata; longer criteria remain prose | Structured AND/OR rules, exclusions, missing fields, evidence and effective dates |
| Application guidance | Application-process paragraphs and follow-up questions | Ordered steps, required/conditional documents, verified application links and deadline status |
| Dynamic follow-up | Remembers previous scheme(s) and field | Remember and revise citizen profile, selected result and application progress |
| Autonomous navigation | Fixed intent router and retrieval fallback | Goal-driven collect → assess → clarify → recommend → guide loop |
| Up-to-date information | Manually maintained JSON, source URLs and global date | Per-source verification, change detection, review queue and atomic version publication |
| Accessibility | Text, voice, bilingual UI, responsive styling | Guided forms, editable transcript, keyboard checks, readable result states and speech controls |

### Important distinction

Ranking relevance is not proof of eligibility. A result must show one of: **potential match**, **more information needed**, **does not meet a recorded rule**, or **rules need verification**. Only the responsible government authority confirms approval. Search similarity must never become an eligibility percentage.

## 4. Findings to address before adding breadth

### Reproduced with lightweight local probes during this review

- `profile_from_text("I am not a farmer")` returns the `farmer` audience: negation is ignored.
- `profile_from_text("I am 30 years old, my daughter is 8 years old")` records age 30 and adds `senior` and `girl_child`. The vocabulary includes the generic word `old`, and the extractor does not distinguish applicant and dependent ages.
- `profile_from_text("I am a farmer in Bihar, my annual family income is 200000")` retains farmer and an income *need*, but no location or income value.
- In the routing/state flow, `I am a farmer` followed by `I need a loan` broadens recommendations to unrelated audience groups. Discovery results do not populate scheme memory through the pipeline, and there is no stored citizen profile.

### Source-level gaps and risks

- `Profile` contains only audiences, needs, age and gender. Adding UI fields alone would not make recommendations use those fields.
- `match_schemes` applies tag scores and limited filters. `requires` is a ranking penalty rather than a complete eligibility condition; an unmatched audience may also exclude a valid alternative route.
- `check_eligibility` in MCP returns criteria and echoes user context; it does not evaluate that context.
- Discovery form handling duplicates logic in the router and does not establish a selected scheme for subsequent application guidance.
- `demo._bot_text` and CLI output skip source rendering for discovery. The discovery answer does not expose the match reasons already available in `Match`.
- The scheme loader drops the raw JSON `checked` field. A global `as_of` date cannot establish each rule's freshness. Seven entries currently contain review notes.
- Documents are embedded in application prose; deadlines and application progress have no structured representation.
- Existing evaluation primarily checks intent, scheme, field and language. Passing it does not prove legal/policy accuracy or full eligibility correctness.
- Warm-up depends on retrieval/model initialization. Plan a text-capable fallback when optional speech or semantic search fails.
- Docker downloads models before switching from root to `appuser`, without an explicit shared model-cache path. Investigate cache access at runtime; this is a source-level risk, not a newly reproduced Docker failure.
- The current MCP subprocess regression reads stdout without an overall deadline; a failed server can hang the suite.
- Feedback stores question and answer text. Richer profile data requires a clear retention/redaction policy.

**Baseline evidence:** 102 tests passed earlier in this chat before navigator feature work. The repository contains 131 golden and 45 holdout cases. No full suite, new model benchmark, Docker run, or policy audit was performed for this planning document. Existing reported accuracy numbers must not be presented as a fresh measurement.

## 5. Target architecture

```mermaid
flowchart TD
    UI[Gradio / CLI / MCP] --> Input[Text or speech transcript]
    Input --> Profile[Parse, confirm and update session profile]
    Profile --> Navigator[Navigator: choose the next useful action]
    Navigator --> Candidates[Find candidates in verified catalogue]
    Candidates --> Rules[Evaluate structured eligibility rules]
    Rules --> Missing[Ask for missing or conflicting facts]
    Missing --> Profile
    Rules --> Results[Rank and explain potential matches]
    Results --> Plan[Selected scheme application plan]
    Plan --> Progress[Documents and step progress]
    Sources[Official sources] --> Staging[Fetch, compare and validate]
    Staging --> Review[Review rule and content changes]
    Review --> Catalogue[Versioned published catalogue]
    Catalogue --> Candidates
    Catalogue --> Rules
    Catalogue --> Plan
```

Use a single domain service shared by web, CLI and MCP. Keep presentation code out of eligibility decisions. A deterministic state machine is sufficient for the first navigator; an optional language model may propose typed profile updates later, but verified rules determine screening outcomes.

### Proposed domain models

- **CitizenProfile:** applicant age, state/UT, district when required, rural/urban residence, occupation, income amount with currency/period/individual-or-household basis, education, optional social category/disability details, needs and scheme-specific facts. Store unknown separately from false or zero. Track where each value came from and whether the user confirmed it. Keep dependents separate from the applicant.
- **SchemeRecord:** stable ID, bilingual content, jurisdiction, active/closed/unknown status, rule version, eligibility expression, benefits, documents, application steps, official information URL, application URL, deadline data, effective dates, verification date and review status.
- **EligibilityAssessment:** each evaluated rule, pass/fail/unknown result, missing fields, reasons, source references and overall screening status.
- **NavigatorSession:** profile, pending question, candidate IDs, selected scheme, current stage, bounded conversation history and application progress. One instance per user session.
- **ApplicationPlan:** versioned ordered steps and document requirements; distinguish required, optional and conditional items. A completion checkbox records the user's preparation, not government submission or approval.

Rule expressions should support explicit `all`, `any`, comparisons, membership, jurisdiction and exclusions. Use a validated operator allowlist, never executable expressions. Unknown values propagate through AND/OR correctly; a satisfied alternative branch must not require unrelated facts. Expired or disputed rules cannot silently produce a confident match.

## 6. Implementation milestones and acceptance criteria

### M0 — Baseline and focused repairs

**Files:** discovery, responder, pipeline, demo, offline/doctor, tests and packaging.

- Record current test/evaluation results and installed dependency versions; preserve existing local edits.
- Add regressions for negation, misleading `old`, dependent ages, profile correction and multi-turn discovery.
- Fix those cases without breaking named-scheme questions or comparison routing.
- Unify discovery behavior across the form and chat; show reasons and source links.
- Investigate model initialization failures, Docker cache ownership, and subprocess timeouts.

**Done when:** the reproduced cases behave correctly, failures terminate with useful messages, and established routing/language behavior does not regress.

### M1 — Verified structured catalogue

**Files:** extend `kb.py`; add proposed `catalogue/schema.py` and `data_pipeline/validate_catalogue.py`.

- Add backward-compatible schema/version handling; legacy entries remain informational until rules are verified.
- Capture per-rule evidence, jurisdiction, effective dates, documents, application routes and deadline status.
- Start with five varied existing schemes after checking authoritative sources; do not turn prose into executable rules without review.
- Validate unique IDs, rule references, bilingual fields, allowed URLs, dates, income units and cross-field consistency.
- Preserve original records and support rollback to a known catalogue version.

**Done when:** every pilot rule and application step is traceable to evidence; unverified records are visibly distinguished; migration preserves existing scheme lookup.

### M2 — Profile and eligibility engine

**Files:** proposed `agent/profile.py`, `agent/eligibility.py`; adapt discovery and session state.

- Normalize state/UT names, income periods and numeric formats; ask about ambiguous amounts.
- Implement negation, explicit corrections, applicant/dependent separation and unknown values.
- Request sensitive profile fields only when a candidate rule needs them; allow skipping.
- Evaluate eligibility before ranking; relevance ranking orders viable/unknown candidates without overriding rule failures.
- Expose matched conditions, unmet conditions, unanswered questions and evidence in both languages.

**Done when:** boundary values, exclusions, AND/OR alternatives and incomplete profiles have independently expected results; no missing fact is treated as confirmed eligibility.

### M3 — Conversational navigator

**Files:** proposed `agent/navigator.py`; integrate responder, pipeline, CLI, MCP and demo.

- Implement stages: understand goal → collect minimum profile → assess → clarify → recommend → select → guide.
- Choose the next question from unresolved rules, prioritizing questions useful across several candidates.
- Merge subsequent answers and recalculate; explicit corrections replace old facts.
- Provide an editable profile summary and a clear reset operation.
- Keep named-scheme information available at any stage; resolve ambiguous references such as “the second one.”
- Bound automatic transitions and question count; expose manual form editing when parsing is uncertain.

**Done when:** a citizen can describe a need, answer follow-up questions, correct a detail and receive updated explanations within an isolated session, consistently through web, CLI and MCP.

### M4 — Application workspace and UX

**Files:** proposed `agent/application.py`; expand `demo.py`, `ui.py`, bilingual wording and MCP outputs.

- Add a navigator workspace with profile summary, result cards, eligibility details and a selected-scheme application panel.
- Show benefits, why matched, what is still unknown, source date, official route and deadline status.
- Add ordered application steps and a document checklist with progress, conditional requirements and offline office alternatives when verified.
- Distinguish known deadlines, rolling applications, closed windows and unknown dates. Never invent a deadline.
- Support comparison of up to three schemes and downloadable text/JSON guidance containing catalogue version and sources.
- Start with session-only progress; make local save/export an explicit user action. Reset clears profile and progress as well as chat.
- Keep the sharp/glass visual direction, keyboard focus, mobile stacking and reduced-motion support. Check the loading intro on slow connections and failure paths.

**Done when:** a user can move from discovery to a usable application checklist and return to it in the same session; all controls are usable on mobile and keyboard.

### M5 — State schemes and controlled updates

**Files:** proposed `data_pipeline/sync_sources.py`, source registry, review reports and catalogue publication helpers.

- Start with approximately ten verified state schemes across two states, selected by the project's intended audience and source availability. Expand only after the pilot gate passes.
- Prefer official APIs where available; otherwise use permitted official HTML/PDF retrieval. Confirm actual access and schema before designing an adapter.
- Separate online maintenance from offline citizen use. Download → stage → compare → validate → review → publish atomically → rebuild index.
- Use source hashes and timestamps; report changes, missing pages and review age. Retain the last approved snapshot during network failures.
- Review semantic policy changes before activation; scheduled fetching must not automatically approve new eligibility rules.
- Clearly show coverage by state; an unsupported state means incomplete coverage, not citizen ineligibility.

**Done when:** state filtering works, a fixture source change creates a reviewable diff, failed refreshes preserve working data, and the UI reports the active snapshot's freshness honestly.

### M6 — Hardening and release

- Add CI jobs separating lightweight rule tests from cached-model integration checks.
- Add model/backend diagnostics and a shared Docker cache path readable by the runtime user.
- Exercise text-only fallback, failed speech, unavailable sources, corrupted caches and concurrent sessions.
- Redact profile values in diagnostic logs; provide deletion/retention rules for feedback and temporary audio.
- Update main README claims to match measured coverage and results, and document operational ownership of source review.

**Done when:** the acceptance matrix below passes on the supported platforms and all known limitations are recorded with a reproducible example.

## 7. Testing strategy

| Layer | Essential cases | Release gate |
|---|---|---|
| Catalogue validation | Missing evidence, malformed dates, duplicate IDs, invalid rules, unsafe URLs, unavailable Hindi fields | Invalid records cannot enter the published snapshot |
| Eligibility unit tests | Threshold −1/exact/+1; unknown/false/zero; AND/OR; exclusions; district/state restrictions; effective dates | All approved boundary and logic fixtures pass |
| Profile tests | Negation, correction, income units, Hindi numerals, ambiguous age, applicant vs dependent | No silent reinterpretation of ambiguous personal facts |
| Conversation tests | Discover → clarify → revise → select → documents; changed goal; reset | Correct profile and stage transitions; no cross-session leakage |
| Interface integration | Same request through web handlers, CLI and MCP | Consistent rule outcomes, sources and state semantics |
| Retrieval regression | Existing golden set, original holdout, new blind scenarios | Golden ≥95%; report holdout independently; no unexplained regression |
| Application plans | Conditional documents, unknown deadline, expired link/version, completion state | No unsupported requirements or claimed submission |
| Browser/accessibility | 390px and desktop; keyboard; language; loader; slow/rejected requests; empty input | Main journey completes without blocked UI or clipped controls |
| Speech | Real Hindi/Hinglish/English clips, silence, noise, names and numbers | Publish measured recognition/task success; expand to ≥100 consented utterances |
| Update pipeline | Timeout, invalid response, changed policy, rollback, simultaneous reads | No partial/corrupt live publication |
| Runtime | Cold/warm startup, Wi-Fi off, missing model, CPU speech, Docker non-root user | Documented supported startup and graceful degradation |

Create new blind evaluation scenarios before tuning. Record both first-run and subsequent results. Existing routing percentages must be reported separately from eligibility precision, missing-information handling, state coverage and factual verification.

Proposed release targets: zero false “confirmed” outcomes in the curated exclusion/unknown test fixtures; every pilot rule sourced; every pilot scheme has a verified application route or an explicit unknown; no sensitive data in normal logs; no cross-session state contamination. These are targets, not current achievements.

## 8. Run and debug workflow

### Existing commands available now

Run from the repository root. These commands use the current environment rather than installing another one:

```bash
source .v2env/bin/activate
python -m yojana_sahayak.cli --doctor
python -m yojana_sahayak.cli --text "PM Kisan ke liye kaun eligible hai?" --lang en -v
python -m yojana_sahayak.cli --chat -v
python -m yojana_sahayak.cli --gradio --port 7860 -v
```

If port 7860 is already occupied by the current app, reuse it or run a deliberate second preview on 7861. `--doctor --fix` can download missing models; ordinary doctor checks should be run first. A port warning can simply mean the app is already running.

### Baseline and milestone checks

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false python -m pytest tests/ -q
python -m ruff check yojana_sahayak/ tests/
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m yojana_sahayak.evaluate --min-pass 0.95
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python -m yojana_sahayak.evaluate --golden eval/holdout.jsonl --out eval/holdout_report.json --min-pass 0.95
```

The offline commands require cached models. Tests that exercise real retrieval are not lightweight unit tests. Separate them during M6 so routine rule work does not require speech/model downloads. Existing `make eval` only enforces a threshold on its first command; the explicit holdout command above also enforces one.

### Debugging loop

1. Reduce a failure to a minimal synthetic query, profile and catalogue version.
2. Record expected versus actual route, extracted fields, candidate IDs and rule outcome.
3. Isolate the failing stage: transcription → profile → routing → rules → ranking → application plan → rendering.
4. Add a regression at that boundary, then fix the cause.
5. Run the focused check, related integration checks and relevant evaluation scenarios.
6. Save the result and reproduction steps; avoid logging real personal details.

| Symptom | Investigation |
|---|---|
| Wrong matches | Inspect extraction and negation first, then jurisdiction/rules, then ranking |
| Follow-up loses information | Inspect session merge and pending question; compare form and chat paths |
| Wrong financial threshold | Inspect units, evidence and rule version; do not solve by similarity tuning |
| Stale answers | Check active catalogue version, `load_kb` caching and index fingerprint; restart or use planned atomic reload |
| Spinner never ends | Inspect handler exceptions and output shapes; ensure text failure/fallback is rendered |
| Speech unavailable | Doctor, microphone permissions, backend selection, ffmpeg/ffprobe, voice availability |
| Native model crash | Capture OS/runtime/backend and crash output; isolate retrieval vs speech outside the UI. Earlier sandbox crashes in this chat disappeared when run with normal Mac runtime access; do not assume every crash has that cause |
| Docker cannot load cached model | Inspect runtime `HF_HOME`, ownership and offline model path after user switch |
| MCP check hangs | Apply an overall timeout and capture stderr; retain JSON-only stdout |
| Old audio or reset races | Check event cancellation, session request IDs and result ordering |

### Deployment acceptance, after packaging repairs

```bash
docker build -t yojana-sahayak .
docker run --rm -p 127.0.0.1:7861:7860 yojana-sahayak
```

Validate readiness plus a text query, discovery journey and audio upload from the browser. Repeat with network unavailable once model/cache setup is confirmed. Container startup alone is not end-to-end acceptance.

## 9. Suggested delivery slices

| Slice | Contents | Demonstration |
|---|---|---|
| A: correct foundations | M0 + schema and five verified pilots | Explain a match and ask for the missing fact |
| B: complete citizen journey | M2–M4 | Describe need → answer questions → correct profile → compare → application checklist |
| C: central/state pilot | M5 | Change state, see supported coverage, publish a reviewed source update |
| D: release candidate | M6 | Offline browser/CLI/MCP demo with measured tests and documented limitations |

Keep each slice independently runnable. Exact effort depends on source availability and policy-review work; content verification can take longer than coding. Do not add unverified entries just to reach a count.

## 10. Scope boundaries and completion checklist

Initial release guides citizens to official portals or offices. Automatic form submission, document uploads to third parties, OTP handling, government application-status integration, and guaranteed approval are separate projects requiring actual portal support and explicit user actions. A local checklist must be labelled as preparation progress.

- [ ] Source-review findings reproduced and fixed.
- [ ] Verified structured rules and profile migration complete.
- [ ] Multi-turn profile changes update recommendations.
- [ ] Match explanations show evidence and missing facts.
- [ ] Central/state pilot coverage is explicit.
- [ ] Application steps, documents, links and deadline states are usable.
- [ ] Session reset, privacy and user-controlled export are implemented.
- [ ] Reviewed updates, versioning and rollback work.
- [ ] Functional, browser, speech and deployment checks are recorded.
- [ ] README describes only implemented, measured behavior.

**Next implementation step:** start Slice A with the reproduced extraction/context regressions and catalogue design. Complete that gate before expanding scheme coverage.

## Catalogue expansion — 29 November 2026

Added 12 bilingual records: four central and eight state schemes across seven states, increasing the catalogue to 37. Added jurisdiction metadata, per-record source dates, review notes, full-name state recognition and a residence selector. State discovery excludes other jurisdictions and unknown residence. This is a partial M1/M5 delivery; complete rule evaluation and automatic source refresh remain outstanding. See the main README for the additions.
