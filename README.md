# VibeFinder — music for your moment

VibeFinder recommends real songs using a listener's vibe, optional surroundings and language preferences. It combines a music-library interface with an inspectable AI discovery workflow and a predictable prepared demo.

## Original project and new work

This extends the Module 3 **Music Recommender Simulation** (`ai110-module3show-musicrecommendersimulation-starter`). The original system compares listener preferences with structured attributes in a 20-song simulated dataset and returns ranked songs with explanations. The supplied repository already included retrieval, rules/Gemini planning, a critique/revision agent and regression evaluation; these are inherited components.

The extension adds a real-song catalog, automatic environmental context, a Codex adapter, catalog-verified regional seed discovery, a music-library UI with Vibe/Search modes, a separate location console, persistent metadata caching, and a prepared local experience with language overrides and current-catalog tests. The original submission remains in its separate folder.

## Choose an experience

| Route | Purpose | Data and AI behavior |
|---|---|---|
| `/live` | **Main AI workflow for coursework demonstration** | ReccoBeats retrieval, Codex preference planning and candidate ranking; optional live surroundings |
| `/live-test` | Live location test console | Enter a city or coordinates; fetch context and recommend songs |
| `/` | Prepared classroom demo | 447 real prepared songs; local feature ranking; five demo locations; no runtime model/API calls |
| `/test` | Prepared location console | Same local ranking engine with inspectable JSON |

The live workflow is linked from the home page as **Live AI recommendations**. Its failures/fallbacks are disclosed. The prepared experience is useful for demonstrating interaction reliably when network/model latency is unsuitable; it is not evidence of runtime generative AI. A requested **2.4-second loading animation** is presentation delay. Local ranking benchmarks exclude this delay.

## Install, run and test

Python **3.10+** is recommended. The server uses Python's standard library. Install Node.js for the full test suite's browser/Python ranking parity check. Live AI additionally requires the Codex CLI available on PATH, signed in using your own account (`codex login`), supported CLI flags and available subscription allowance. No shared credentials are provided. No ReccoBeats/Open-Meteo API key is configured for this prototype.

```bash
git clone https://github.com/arpangtm/vibefinder-applied-ai.git
cd vibefinder-applied-ai
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.web --port 8000
```

Open **http://127.0.0.1:8000/live** for the actual AI workflow, or **http://127.0.0.1:8000/** for the prepared demo. The server binds to loopback. Allow location only if you want live weather context; the live location console can test a city without granting browser geolocation. External Spotify links open playback outside this app; there is no in-app streaming.

In another terminal with the environment activated:

```bash
python -m pytest -q
python -m eval.run_demo_eval
# Optional historical regressions: these use the original simulated songs.
python -m eval.run_eval
python -m eval.run_context_eval
# Opt-in live integration smoke check: network + your Codex allowance.
python -m eval.capture_live_evidence --run-live
```

If Codex is unavailable, sign in using your own CLI account or use the clearly labeled rules/prepared experience. A healthy login alone does not prove inference: `/api/model/check` makes a real model request. Live cold searches can take tens of seconds because planning, seed verification, catalog/feature retrieval and model ranking are sequential stages. The prepared demo avoids those dependencies.

## Architecture and AI feature integration

[Current Mermaid source](diagrams/architecture.mmd) covers both experiences; [prepared-mode detail](diagrams/instant_demo.mmd) shows preparation versus runtime.

Live Vibe request → input guardrails → retrieved situation/genre notes → schema-constrained Codex preferences → optional regional seed proposals → ReccoBeats title/artist verification and candidate/audio retrieval → ID validation and model ranking → explicit-preference-aware regional blend → explained track list → listener review.

This is an integrated planning/retrieval workflow: model preferences affect catalog queries and audio targets, and the model ranks only supplied real candidate IDs. It does more than display retrieved data beside an unchanged answer. Output validation rejects invented IDs and model errors fall back with warnings. The trace records application steps, provider attribution and candidate counts, not private model chain-of-thought.

The prepared browser downloads local catalog/weather/artwork assets once and computes new rankings locally. Its Python JSON endpoint mirrors the JavaScript engine; parity tests compare selected IDs. Demo city language preferences are defaults that the listener can override, not inferences about their identity.

## APIs and data

| Component | Provider / source | Scope |
|---|---|---|
| Real song IDs, titles, artists, recommendations and available audio features | ReccoBeats | Current live catalog and source of prepared tracks |
| Weather and city timezone | Open-Meteo weather/geocoding | Live requests; dated snapshots in prepared mode |
| Coarse country lookup for browser coordinates | OpenStreetMap Nominatim | Live mode only; not proof of musical preference |
| Structured preferences, regional proposals, candidate ranking | Installed Codex CLI | Actual model calls in live mode; label assistance during preparation |
| Album artwork | Saved provider-linked cover thumbnails in demo; public Spotify metadata in live mode | Covers can be unavailable; source links retained |
| MusicBrainz / original simulated catalog | Legacy adapters | Explicit compatibility options, not the current default |

See [model card](model_card.md) for bias, privacy, source accuracy and failure limitations. Regional association is AI-suggested; lyrics language and artist origin are not verified by ReccoBeats. Match scores are heuristics, not calibrated enjoyment probabilities.

## Current prepared-demo examples

Actual outputs from `python -m eval.run_demo_eval`, with fixed clock `2026-12-01T18:00:00Z`. These are current real catalog results from local ranking, **not AI-generated live responses**. Full machine-readable rows and checks are in [demo_eval.txt](assets/unit9/demo_eval.txt).

```text
Input: {"location": "Kathmandu", "request": "calm acoustic music"}
Provider: local; weather_live: false
1. Chitthi Bhitra — Sajjan Raj Vaidya | language=ne | energy=0.242
2. Fakauna Ma (Retake Sessions) — Garage Music, Sushant KC | language=ne | energy=0.222
3. Phoolko Aankhama — Ani Choying Drolma | language=ne | energy=0.231
4. Barabara — Gen Hoshino | language=ja | energy=0.249
5. Terra De Ninguém — Marcos Valle, Golden Boys | language=pt | energy=0.274
```

```text
Input: {"location": "Tokyo", "request": "fun exciting full of energy songs"}
Provider: local; weather_live: false
1. Mayonaka no Door~Stay with Me — Miki Matsubara | language=ja | energy=0.834
2. テコのテーマ — Mariya Takeuchi | language=ja | energy=0.87
3. Bakemono — Gen Hoshino | language=ja | energy=0.858
4. Descobri Que Eu Sou Um Anjo — Jorge Ben Jor | language=pt | energy=0.884
5. Jogale Huncha Bhet — Nepathya | language=ne | energy=0.866
```

```text
Input: {"location": "Berlin", "request": "happy energetic music", "language": "hi"}
Provider: local; weather_live: false
1. Hum Nashe Mein Toh Nahin (From "Bhool Bhulaiyaa 2") — Arijit Singh, Tulsi Kumar | language=hi | energy=0.736
2. First Class (Kalank) — Pritam, Arijit Singh, Neeti Mohan | language=hi | energy=0.96
3. Main Parwaana - From "Pippa" — A.R. Rahman, Arijit Singh, Pooja Tiwari, Nisa Shetty, Rakshita Suresh | language=hi | energy=0.763
4. Ghungroo (From "War") — Vishal-Shekhar, Arijit Singh, Shilpa Rao, Kumaar | language=hi | energy=0.729
5. Aaj Se Teri — Amit Trivedi, Arijit Singh | language=hi | energy=0.567
```

The Kathmandu and Tokyo cases select three tracks in the demo location's preferred language and two for variety. Explicit Hindi in Berlin overrides that location default. Language labels are preparation estimates. With all languages and the same context, the calm and energetic requests selected tracks averaging **0.239** and **0.861** energy respectively. That demonstrates designed feature sensitivity, not subjective music quality.

## Live AI execution evidence

Capture command (requires network and Codex allowance):

```bash
python -m eval.capture_live_evidence --run-live
```

[Full current live responses and execution traces](assets/unit9/live_evidence.jsonl) include requests, validated profiles, catalog/provider attribution, candidates, ranked tracks, warnings and smoke-check results. A summary of the freshly captured results follows below. These are observed integrations, not a listener satisfaction benchmark.

```text
Input: calm acoustic music for reading
Catalog: reccobeats
Planning: codex; ranking: codex
1. Arabesque No. 1 — Claude Debussy, Hikaru Shirosu
2. Pink Moon — Nick Drake
3. sunflower ‘24 — November Ultra
Warnings: ["2 AI seed suggestions had no verified title/artist match and were omitted."]
```

```text
Input: fun exciting full of energy songs
Catalog: reccobeats
Planning: codex; ranking: codex
1. September — Earth, Wind & Fire
2. Don't Stop Me Now — Queen
3. Waka Waka (This Time for Africa) [The Official 2010 FIFA World Cup (TM) Song] (feat. Freshlyground) — Shakira, Freshlyground, John Hill, Emile Kojide, Eugene Victor Doo Belley, Jean Ze Bella, Shakira feat. Freshlyground, Shakira featuring Freshlyground, Freshleyground
Warnings: []
```

```text
Input: happy music for a morning walk no metal
Catalog: reccobeats
Planning: codex; ranking: codex
1. Banana Pancakes — Jack Johnson
2. The 59th Street Bridge Song (Feelin' Groovy) — Simon & Garfunkel
3. Remind Me - Remastered — Patrice Rushen
Warnings: []
```

```json
{
  "summary": {
    "passed": 3,
    "total": 3,
    "scope": "Live integration smoke checks; not listener satisfaction or geographic/language verification."
  }
}
```

## Reliability and guardrail evidence

Fresh full-suite output:

```text
156 passed in 1.84s
```

[Full pytest output](assets/unit9/pytest.txt). Tests cover model failure and provider attribution, schema/ID validation, title and artist verification, context/explicit preference handling, catalog caches, local language overrides and browser/Python parity.

Current real prepared-catalog harness:

```text
SUMMARY: 10/10 passed; current 447-track prepared catalog; fixed clock 2026-12-01T18:00:00+00:00; zero external requests.
```

| Input / condition | Expected guardrail or behavior | Observed result |
|---|---|---|
| Demo location `Sydney` | Reject unsupported demo city; suggest live experience | PASS: clear ValueError lists the five prepared cities |
| Language `not-a-language` | Reject invalid preference | PASS: `Unknown language preference.` |
| Search mode `invalid` | Reject invalid mode | PASS: `Invalid search mode.` |
| `top 3 calm music no rock` | Three results excluding rock tags | PASS on the current prepared catalog |
| Same request and fixed clock repeated | Identical ranked IDs | PASS for all six catalog scenarios |
| Calm versus energetic, same location and all languages | Higher mean energy for energetic request | PASS: 0.239 → 0.861 |

The original 17-case evaluation and seven context cases remain useful historical regression checks, but operate on simulated tracks. They do not measure current real-song satisfaction. Current human taste ratings have not been collected.

## Design decisions and trade-offs

- **Audio features plus interpretation:** real features provide measurable ranking inputs; Codex handles descriptions beyond literal title matching. Catalog checks prevent treating model-proposed songs as verified metadata.
- **Prepared and live experiences:** requested instant demo interaction requires avoiding live API/model stages. The limited demo catalog and weather snapshots are disclosed; live discovery remains available separately.
- **Language control and variety:** an override avoids treating location as identity. A local blend and artist variety reduce repetition, while remaining limited by label quality and catalog coverage.
- **Failures are visible:** cached metadata and rules can improve availability, but a fallback is attributed rather than counted as successful AI inference.
- **Human review:** listeners judge the final music fit; passing technical checks does not establish cultural relevance or enjoyment.

## Reflection, portfolio and submission

[Model card](model_card.md) contains limitations, misuse prevention, observed tests and a reflection draft grounded in the conversation. **Review the personal draft before submission.** The original all-country repetition, missing artwork and slow live interactions shaped the current design. The project illustrates that reliability, honest provenance and interaction speed matter alongside model output.

- [Timed presentation and demo runbook](PRESENTATION.md): 5–7 minute spoken presentation plan.
- [Submission checklist and rubric mapping](SUBMISSION.md).
- [Development record and execution evidence](ai_interactions.md).
- [Public code repository](https://github.com/arpangtm/vibefinder-applied-ai).

No course submission is performed automatically. A video is optional under the rubric; textual command/input/output evidence is included here. Historical provider notes and earlier model-card versions are archived in `assets/history/` and `assets/base_*` rather than presented as the current implementation.
