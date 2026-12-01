# Instant demo model / ranking disclosure

The default experience is a local text-and-audio ranker over 447 real prepared ReccoBeats recordings. It matches common mood/activity terms to desired audio features, compares available energy/valence/acousticness estimates, and applies a language preference plus artist variety. Its match percentage is a heuristic score, not a probability that a listener will enjoy a song.

Codex assisted with preparation of estimated language and genre labels; known-identity samples were reviewed. Lyrics language has not been independently verified. The demo does not infer nationality or a person's language from location: each prepared city has a clearly scoped demo language preference that users can override. No generative model runs during the instant demo. Unfamiliar free-text vibes may require one of the supported mood/activity terms.

Weather is a labeled prepared snapshot, while time and season are calculated from the selected city's current local date/time. There are five prepared cities. The live experience, including real APIs and Codex calls, is separately available at /live.

---

Earlier model card for the live/coursework implementation follows.

# VibeFinder model card — MusicBrainz version

## Purpose and intended use

Educational music discovery based on an explicit listener request and optional surroundings. The browser retrieves real MusicBrainz recordings and ranks community-tag matches, optionally using Codex. The original 20-song simulated dataset is retained only for CLI and deterministic base-project regression tests.

## Components and data

MusicBrainz supplies recording IDs, artist credits, release metadata, duration and community tags. Open-Meteo supplies weather and timezone. Python derives local time and meteorological season. The original preference planner uses retrieved notes with rules, Gemini or the installed Codex CLI. Weighted tags combine explicit preferences and coarse environmental defaults. Codex can rerank only the supplied real recording IDs. No fixed artist pools remain.

No measured per-track mood, energy, tempo, acousticness or calibrated enjoyment probability is claimed. MusicBrainz does not supply streaming clips; Cover Art Archive supplies album covers by MusicBrainz release IDs; letter tiles remain when artwork is missing or unavailable. Model fit scores are subjective judgments.

## Limitations and biases

MusicBrainz community tags may be sparse, inconsistent or incorrect. Tag-query results are not popularity charts; niche recordings, remixes and alternate credits can appear. Weighted weather associations reflect author choices and may not fit a listener's culture, activities or personal taste. Season uses hemisphere/month boundaries and omits local wet/dry seasons. An English-oriented planner and metadata coverage limit discovery. Similar contexts may reasonably overlap; different location names are not a reason to force arbitrary music variation.

Explicit taste receives higher tag weights than environmental suggestions. The trace exposes queries, tag weights, source and provider. This improves inspectability but does not prove recommendation quality.

## Potential misuse and prevention

Do not infer mental health, personality or actual feelings from weather/location. Do not track listeners covertly, fabricate measured audio features, or silently substitute fake songs on service failure. Location requires browser permission, denied permission retains device-time discovery, metadata links identify the source, and API failures clear old result displays. Inherited text guardrails are limited heuristics rather than comprehensive safety or crisis support.

## Privacy and external services

Approximate coordinates go only to the local Python server and Open-Meteo. They do not go to MusicBrainz or the model, and are not written to request logs or browser storage. MusicBrainz receives recording/artist searches or community-tag queries. Codex receives the listener description, retrieved music notes, real candidate metadata, and coarse weather/time/season context for reranking. Favorites are stored locally as metadata.

The Codex adapter reuses the CLI's saved ChatGPT login without reading/exporting credentials. It runs read-only with application tools disabled, ignored user config and ephemeral sessions. This consumes subscription allowance and is intended for local personal use. MusicBrainz calls are serialized with at least 1.1 seconds between starts, and successful results are cached in memory for 30 minutes. Retry handling respects short Retry-After values. The original CLI recommender still writes local logs when used.

## Reliability and evaluation

100 automated tests pass; original base evaluation passes 17/17; seven base context cases remain repeatable. Tests cover escaped recording/artist fields, MusicBrainz normalization, missing data, context-dependent queries, cache behavior, 503 handling, actual provider attribution, model fallback and candidate-ID grounding.

Live title search returned Blinding Lights by The Weeknd, ID 1227659f-a933-4549-8fc4-d839b4cd3d45. A live rainy winter-night versus sunny summer-afternoon comparison produced 0/5 top-five ID overlap. Those are two specific tests, not evidence that every location should return unique tracks or that users liked the results. MusicBrainz intermittently returned 503 responses; a partial sunny-context result was returned with a warning. An additional actual Chicago/Sydney comparison in Offline mode returned identical lists, showing that tag weights alone are insufficient for all similar-weather cases. The test console now exposes Codex versus Offline and displays the provider actually used. Human taste ratings and a real device-location permission grant remain unverified.

Evidence: assets/musicbrainz_live_evidence.json, assets/musicbrainz_context_live_evidence.json, assets/musicbrainz_context_queries.json and the musicbrainz_*_output.txt files. Earlier Apple API evidence is historical and is not the current provider.

## Collaboration with AI — student reflection to complete

Implementation record: Codex inspected the existing repository and Week 8 requirements, proposed optional context priors, added the browser app and context module, expanded rule synonyms, added behavioral tests, ran evaluation, and prepared documentation. After user feedback, Codex replaced the landing layout with a music-library UI, removed manual surroundings inputs, implemented automatic location resolution and a location test endpoint, and connected the installed subscription-backed Codex CLI. The user proposed weather/season/time-aware discovery and feel-based searching rather than only title matching.

**Your own reflection is still required. Do not submit these prompts unchanged:**

- How did you collaborate with AI, and which parts did you inspect or change yourself?
- Which AI suggestion did you accept, and why?
- Which suggestion did you reject or revise, and why? Record a real decision; none has been attributed to you here.
- What surprised you personally while testing reliability? Use an observed output and explain what you learned.

## Human evaluation — pending

No human satisfaction ratings have been fabricated. After reviewing the interface, record request, context, expected behavior, actual picks, your judgment, and changes in a Markdown table or JSON file in `assets/`.

## Portfolio reflection — student to complete

Write a short paragraph explaining what this project says about you as an AI engineer, grounded in your actual decisions and testing experience. The archived base-project model card is in `assets/base_model_card.md` and should not be mistaken for this extension's personal reflection.

## Actual city comparison by ranking mode

An initial Chicago/Sydney Offline comparison returned identical lists (5/5 overlap). Repeating the live endpoint test with Codex produced 1/5 overlap, with four different tracks. Both responses identified their actual provider as codex and their catalog as musicbrainz. Sydney retained a partial MusicBrainz service warning. This demonstrates a difference between tag-only ranking and model reranking in these two runs; it does not establish broader music-fit accuracy or promise different tracks for every location. Evidence: assets/musicbrainz_codex_city_evidence.json.
