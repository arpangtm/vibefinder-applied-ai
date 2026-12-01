# AI development and execution record

## Provenance

The source project already contained the agent, retrieval, Gemini/rules planner, base evaluation harness and first-person narratives below. Those inherited narratives are historical source material, not new claims about this extension or the current student. Current additions: automatic environment resolution, Codex adapter, real catalog discovery, regional handling, library UI, and prepared local demo.

## Unit 9 submission preparation

The user requested comparison against the authenticated Unit 9 rubric, then authorized completing the preparation. Codex updated documentation, diagrams, a current-catalog evaluation harness, reproducible evidence, and a presentation outline. The default demo remains local; the linked `/live` route performs actual model/API calls. No runtime AI inference is claimed for the prepared demo.

- New current-catalog harness: `python -m eval.run_demo_eval`; fixed clock, real prepared recordings, language selection, energy comparison, exclusions, repeatability and invalid inputs.
- Actual output: [demo evaluation](assets/unit9/demo_eval.txt), [pytest](assets/unit9/pytest.txt).
- Opt-in actual live runs: `python -m eval.capture_live_evidence --run-live`; [structured execution traces](assets/unit9/live_evidence.jsonl). These contain application decisions and provider attribution, not private model chain-of-thought.
- Current architecture: [Mermaid source](diagrams/architecture.mmd).
- Student reflection is an evidence-grounded draft for personal review in `model_card.md`.

## Observed user decisions

Accepted: use ReccoBeats after comparing music APIs and finding MusicBrainz searches insufficient for the desired experience. Revised/rejected: the proposed background refinement approach, because location changes must respond promptly in a classroom demonstration. The final demo computes ranking locally from a prepared catalog. The user also replaced the landing-page layout with a music-library interface and requested a short loading animation. That animation is presentation delay, not AI inference time.

---

## Archived development record (includes inherited source-project narrative)

# AI Interactions Log

This file covers the stretch features I attempted for Project 4: the agentic workflow enhancement (with saved reasoning traces), the evaluation harness, and multi-source retrieval. It also records how I used an AI agent to build the project.

---

## Agentic Workflow Enhancement

### What the agent in my system does

VibeFinder's agent (`src/agent.py`) runs a decision chain on every request instead of a single function call:

1. **check_input** - is the request usable? strip injection text, flag crisis language
2. **retrieve** - search three sources (situation notes, genre guide, song titles)
3. **plan** - turn the request plus retrieved hints into a preference profile (Gemini if configured, rules otherwise, rules as a fallback if Gemini fails)
4. **validate_profile** - drop anything the catalog can't use, clamp or drop bad numbers
5. **recommend** - run the base scorer as a tool
6. **critique** - grade its own list: confidence, is the requested mood in the top 3, is the energy close
7. **revise** - if there are issues, switch weighting strategy (mood_first or energy_first) and call the scorer again, up to 2 more times
8. **decide** - compare all attempts and keep the one with the fewest issues, then the highest confidence
9. **done** - write the whole trace to `logs/agent_trace.jsonl`

The important part for me was step 8. My first version just kept the last attempt, which was sometimes worse than the first one. Comparing attempts made the loop actually useful.

### Saved reasoning traces

Full traces are committed in two places:

- [`assets/agent_traces.txt`](assets/agent_traces.txt) - readable output from `python -m src.vibefinder --trace` for three requests
- [`assets/agent_trace_sample.jsonl`](assets/agent_trace_sample.jsonl) - the raw JSON log the agent writes, one line per request, for all the sample runs

Two of them embedded here:

**Trace 1: a conflicting request, where the agent revises twice and then admits it can't fully satisfy it**

```
$ python -m src.vibefinder --trace "slow happy songs"

Agent trace:
  1. check_input: {"ok": true, "text": "slow happy songs", "reason": ""}
  2. retrieve: {"query": "slow happy songs", "negated": [], "hits": []}
  3. plan: "Rule planner built {'mood': 'happy', 'energy': 0.22} from {'mood': 'request text', 'energy': 'request text'}"
  4. validate_profile: {"profile": {"mood": "happy", "energy": 0.22, "k": 5}, "warnings": []}
  5. recommend: {"strategy": "balanced", "top": ["Rooftop Lights", "Sunrise City", "Moonlit Sonata Study", "Spacewalk Thoughts", "Pine Smoke"], "confidence": 0.636, "issues": ["energy_mismatch"]}
  6. revise: {"strategy": "energy_first", "top": ["Moonlit Sonata Study", "Spacewalk Thoughts", "Pine Smoke", "Rooftop Lights", "Library Rain"], "confidence": 0.663, "issues": ["mood_missing_in_top3"]}
  7. revise: {"strategy": "mood_first", "top": ["Rooftop Lights", "Sunrise City", "Moonlit Sonata Study", "Spacewalk Thoughts", "Pine Smoke"], "confidence": 0.645, "issues": ["energy_mismatch"]}
  8. decide: {"chosen_strategy": "energy_first", "compared": {"balanced": {"confidence": 0.636, "issues": ["energy_mismatch"]}, "energy_first": {"confidence": 0.663, "issues": ["mood_missing_in_top3"]}, "mood_first": {"confidence": 0.645, "issues": ["energy_mismatch"]}}}
  9. done: {"ok": true, "seconds": 0.0014}
```

What's going on: the balanced ranking put happy songs on top, but they're all high energy, so the critic flagged an energy mismatch. Energy-first fixed the energy but lost the mood. Mood-first went back to the energy problem. Every option had one issue, so the agent picked the one with the best confidence and the user gets a warning that the catalog can't do both.

**Trace 2: two retrieved notes combining, plus an exclusion**

```
$ python -m src.vibefinder --trace "rainy day study session, no jazz"

Agent trace:
  1. check_input: {"ok": true, "text": "rainy day study session, no jazz", "reason": ""}
  2. retrieve: {"query": "rainy day study session", "negated": ["jazz"], "hits": [{"source": "situations", "title": "Rainy day", "score": 2.5, "matched": ["rainy"]}, {"source": "situations", "title": "Studying and deep focus", "score": 2.25, "matched": ["study"]}]}
  3. plan: "Rule planner built {'mood': 'melancholy', 'energy': 0.35, 'likes_acoustic': True, 'genre': 'lofi', 'exclude_genres': ['jazz']} from {'mood': 'situation: Rainy day', 'energy': 'situation: Rainy day', 'likes_acoustic': 'situation: Rainy day', 'genre': 'situation: Studying and deep focus', 'exclude_genres': 'request text'}"
  4. validate_profile: {"profile": {"genre": "lofi", "mood": "melancholy", "energy": 0.35, "likes_acoustic": true, "exclude_genres": ["jazz"], "k": 5}, "warnings": []}
  5. recommend: {"strategy": "balanced", "top": ["Library Rain", "Focus Flow", "Pine Smoke", "Rainy Day Blues", "Midnight Coding"], "confidence": 0.711, "issues": []}
  6. decide: {"chosen_strategy": "balanced", "compared": {"balanced": {"confidence": 0.711, "issues": []}}}
  7. done: {"ok": true, "seconds": 0.0014}
```

The plan step shows where each field came from. Mood, energy and acoustic came from the rainy day note (the stronger match), and genre came from the studying note, which only filled the gap. "Jazz" was pulled out before retrieval so it became an exclusion instead of matching the jazz genre note.

---

## Test Harness / Evaluation Script

`python -m eval.run_eval` runs 17 predefined requests, checks each one against a written expectation, runs each request a second time to make sure the answer doesn't change, and prints a summary. It exits with code 1 if anything fails so it could run in CI.

```
17/17 checks passed | 17/17 gave identical results on a second run | average confidence on answered requests: 0.71
```

Full table: [`assets/eval_report.md`](assets/eval_report.md). Raw console output: [`assets/eval_output.txt`](assets/eval_output.txt).

---

## RAG Enhancement: multi-source retrieval

Retrieval searches three different sources, each doing a different job:

| Source | File | What it adds |
|---|---|---|
| Situation notes | `knowledge/situations.md` | Turns activities and feelings into numbers ("rainy day" means melancholy, low energy, acoustic) |
| Genre guide | `knowledge/genres.md` | Maps the way people actually say genres onto catalog genres ("rap" means hip hop, "lo-fi" means lofi) |
| Song titles | `data/songs.csv` | Lets someone ask for "more like Library Rain" and uses that song's features as the profile |

Before/after is documented in the README ("Retrieval on vs off"). The short version: with retrieval off, 4 of 5 everyday requests ("music for my workout", "help me fall asleep") get refused because they contain no genre or mood word. With it on, all 5 get answered, and "songs for a romantic dinner" goes from 0.50 to 0.84 confidence.

One thing I had to fix: "more like Library Rain" was also retrieving the rainy day note because of the word "Rain" in the title. Now song titles are matched first and removed from the query before searching the other sources.

---

## How I used an AI agent to build this

**Tool:** Claude, working as an agent with access to my repo, a terminal and the course page.

**What I asked for:** I pointed it at the assignment page and my fork and asked it to set the project up in my Documents/code folder and complete the assignment. The fork was still the empty Module 3 starter, so in practice that meant two jobs: finish the base recommender, then extend it into the Project 4 system. Along the way I steered it with follow-ups like "make it run without an API key", "every guardrail should tell the user what it changed", and "save the traces, don't just print them".

**What it generated or changed:**

- `data/songs.csv` - 10 new songs across 10 new genres
- `src/recommender.py` - loading, scoring, ranking, artist penalty, the `Recommender` class
- `src/main.py` - fixed the broken import (`from recommender import` failed when run as a module) and added five profiles
- New files: `src/retriever.py`, `src/planner.py`, `src/llm.py`, `src/guardrails.py`, `src/agent.py`, `src/vibefinder.py`, `src/formatting.py`, `knowledge/*.md`, `eval/run_eval.py`, `tests/test_recommender_extra.py`, `tests/test_ai_layer.py`, `diagrams/architecture.mmd`
- Ran the tests and the eval after each change and saved the outputs into `assets/`

**What I verified or fixed by hand, and where the agent got things wrong:**

- **The negation bug.** "road trip music, no country, nothing too sad" parsed "country nothing" as one phrase, so "sad" was never handled. The test caught it. The fix was a lookahead in the regex so a captured phrase can't run into the next negation word.
- **Retrieval leaking.** "more like Library Rain" pulled in the rainy day note. I only noticed because I read the "Based on these notes" section instead of just the song list.
- **Weak secondary notes.** "late night drive" matched both the late night note and the road trip note (via "drive"), and the road trip note was adding a high positivity target that made no sense for a moody night drive. Now a second note only fills gaps if it scored at least 80% as well as the best one.
- **Clamping vs dropping.** The first guardrail clamped every out-of-range number. I changed it so wildly out-of-range values (energy 7 on a 0-1 scale) get dropped, since clamping would turn a guess into "maximum energy".
- **Fake confidence.** "music that's not sad" came back at 0.97 confidence because lots of songs perfectly match a single positivity target. That's not real confidence, so single-preference requests now cap at 0.50 with a note asking for more detail.
- **Crisis handling.** The first version of the crisis check added the support message but still served the saddest songs in the catalog. I had it steer those requests toward calm songs instead.
- **The Gemini path is not verified against the real API.** I didn't have a key, so it's only tested with fake model functions. That's the least trustworthy part of the code and I've said so in the README.

**Design suggestions I pushed back on** are written up in the model card (section 9). The main ones: I didn't use embeddings and a vector store for retrieval because it was too much machinery for 30 notes, and I made the LLM optional instead of central so the eval could be deterministic.

## Week 8 environment-aware extension — November 20, 2026

User direction: create a separate copy in Code, choose the music recommender for Week 8, add weather/season/time/location context, and support searching by desired feeling rather than title alone.

Codex work: reviewed the authenticated Week 8 project requirements and existing code; added an optional environment profile, browser interface, opt-in weather lookup, separate title/artist search, mood synonym support, behavioral tests, context ablation evidence, and updated documentation. The existing repository already contained retrieval and an optional Gemini planner; these are reused rather than represented as newly invented components.

No decisions about suggestions accepted/rejected by the student have been invented. The new model card contains personal reflection prompts for the student to complete after review. No GitHub publication or course submission was performed.

## Music app revision

User correction: replace the landing page with a Spotify/Apple Music/YouTube Music-style library, calculate surroundings in the background, provide a location test endpoint, add a Vibe/Search toggle, and use the current Codex subscription if supported. Codex verified installed CLI authentication, implemented a local structured-output adapter, server-side Open-Meteo context resolution, track rows and saved tracks, a separate test console, and integration tests. A live model request succeeded. Open-Meteo's current-variable route reported overload during testing; its compact current-weather response worked, so a tested fallback was added. These are observed implementation facts, not a substitute for the student's own reflection.

## Real music API integration

After asking whether song names were API-sourced, the user explicitly requested a free API. Codex connected the public Apple iTunes Search API, verified live song metadata, added artwork/store links/promotional previews with an official Apple Music badge and iTunes attribution, and implemented candidate-ID-constrained Codex ranking. Apple does not expose measured mood/energy features here; the app does not fabricate them. Offline mode uses labeled artist/style retrieval without track-level fit scores. The original simulated dataset remains for regression tests. Live Search and Vibe results are in assets/live_music_api_evidence.json.

## MusicBrainz switch

User reported repeated songs across locations, rejected iTunes, then explicitly selected MusicBrainz. Codex removed the three fixed artist pools, added escaped title/artist queries, community-tag discovery weighted by explicit taste and weather/time/season/temperature, one-request-per-second throttling, response caching, bounded 503 retries, recording-ID normalization, and source links. Audio preview/Apple badges were removed from the current UI. The UI clears old results during new searches and reports failures rather than leaving stale songs visible. Actual live title search and a zero-overlap two-context comparison are recorded in musicbrainz_* evidence. Intermittent MusicBrainz 503s and partial results are disclosed. Personal student reflections remain unfilled.

Actual location testing revealed that Chicago and Sydney still shared the Offline list. Codex exposed a Codex/Offline selector in the console, changed the live endpoint's default to Codex while retaining explicit deterministic local tests, and displayed actual provider/fallback warnings. An explicit Codex city test returned 1/5 overlap; the Offline result was 5/5 overlap. Both observations are documented, and no unique-playlist guarantee is claimed.

## Album artwork

User identified letter-tile placeholders as missing cover images. Codex added Cover Art Archive URLs using valid MusicBrainz release-group and release IDs, bounded alternate-edition candidates, image-error fallback to initials, CSP support for Cover Art Archive/Internet Archive redirects, and selected-track artwork. Cover images remain optional, not fabricated. No extra per-recording MusicBrainz lookup is needed to construct these URLs.


Instant-demo preparation: Codex was used in bounded offline preparation batches to estimate lyrics-language and genre labels for real ReccoBeats recordings. Unknown labels were excluded from language pools; known title/artist samples were reviewed. These are estimated labels, not verified lyrics metadata. Runtime matching is local deterministic text/audio-feature ranking and makes no generative-model calls.
