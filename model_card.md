# VibeFinder model card

## Purpose and intended use

An educational music discovery app that combines a listener's description with optional surroundings. It extends the Module 3 Music Recommender Simulation. It suggests songs and explains its selections; listeners decide what to play through external Spotify links. It does not diagnose feelings or promise enjoyment.

## Components, data and algorithm

**Prepared demo (`/`, `/test`):** 447 real ReccoBeats recordings and available audio-feature estimates, local cover thumbnails, Codex-assisted language/genre estimates, and five prepared Open-Meteo weather snapshots. The ranker compares energy, valence and acousticness against preferences extracted through a local mood/activity lexicon, then applies genre exclusions, language preference and artist variety. City-local time and meteorological season are calculated now. No generative model or external API runs for demo searches. Match percentages are heuristic similarities, not probabilities.

**Live AI (`/live`, `/live-test`):** the Python agent retrieves situation/genre notes and interprets the request with schema-constrained Codex output. Regional seed proposals are checked against ReccoBeats titles and credited artists. Real candidate metadata and available audio features are passed to candidate-constrained model ranking. Invalid IDs are rejected; provider failures and rules fallbacks are disclosed. Explicit preferences take priority over coarse context. Country association is an AI suggestion, not ReccoBeats verification of artist origin or lyrics language.

**Inherited components:** the original 20 simulated songs, rules/Gemini planner, retrieval and critique/revision loop remain available in the CLI and regression suite. They must not be confused with the current real-song catalog or claimed as newly added by this extension. MusicBrainz is a legacy adapter, not the current default provider.

## Limitations and biases

- The demo supports Kathmandu, Mumbai, Tokyo, Rio de Janeiro and Berlin only. Its prepared catalog is uneven across languages and is not representative of each country's music.
- Location does not establish a listener's language or nationality. Demo city language preferences are overrideable presentation defaults. Live artist associations and demo language labels can be wrong; lyrics were not independently verified.
- Weather-to-music associations are author-chosen heuristics, not validated psychological claims. Meteorological seasons omit local wet/dry seasons.
- The local English-oriented lexicon supports common requests but cannot interpret arbitrary natural-language descriptions. Unknown descriptions produce a warning.
- ReccoBeats coverage and metadata may be incomplete. Codex may propose inaccurate seeds or fit judgments. API/title verification does not prove cultural relevance or subjective musical fit.
- The 2.4-second demo loading animation is intentional presentation delay. Ranking measurements exclude that animation and DOM rendering.
- No in-app streaming or previews are provided. Live requests depend on external availability, authentication and subscription limits. There is no measured listener satisfaction benchmark.

## Potential misuse and prevention

Do not infer mental health, personality or language from location/weather, or present heuristic match scores as calibrated enjoyment probabilities. Location access is opt-in. The app offers explicit preferences, source links and visible provenance. Model output is constrained to supplied catalog IDs. Input validation, bounded provider requests, cache/cooldown logic and disclosed fallbacks reduce failures. The inherited text guardrails are limited heuristics, not comprehensive protection or professional crisis support.

## Privacy and external services

Demo selections stay local after bootstrap. Saved favorites are browser-local metadata. Live approximate coordinates go to the local loopback server and weather/country services; coarse context and musical requests can go to Codex. ReccoBeats receives catalog searches, seed IDs and feature targets. Precise coordinates are not sent to the model. Public metadata caches exclude user prompts, coordinates and fit judgments. Browser request logging is disabled. The legacy CLI can write local traces; committed examples use test prompts only.

The Codex adapter invokes the installed CLI with its saved login, ephemeral sessions, read-only sandboxing and application tools disabled. It does not export credentials. Each person running live mode needs their own supported Codex installation/login and allowance. The repository contains no shared model account or API key.

## Reliability and observed testing results

- Full automated suite: **156 passed**. Covers catalog validation, model fallback, invalid IDs, provider failures, context handling, local ranking, language overrides, exclusions and browser/Python parity.
- Current prepared-catalog harness: **10/10 passed**, fixed at `2026-12-01T18:00:00Z`. Calm global picks averaged **0.239 energy**, energetic global picks **0.861**. This measures designed audio-feature behavior, not listener enjoyment.
- Live integration smoke results: see `assets/unit9/live_evidence.jsonl` and the README. Provider attribution is checked separately for planning and ranking so a fallback cannot be counted as successful model inference.
- The historical base evaluation is 17/17 on simulated songs. It is regression evidence, not evaluation of the current real-song recommendation quality.
- Human satisfaction evaluation remains unperformed. Record actual ratings before claiming musical quality or cultural accuracy.

Evidence: [current catalog](assets/unit9/demo_eval.txt), [tests](assets/unit9/pytest.txt), [live runs](assets/unit9/live_evidence.jsonl).

## Collaboration with AI — draft for student review

This draft is grounded in decisions recorded in the development conversation. Review and edit it into your own voice before submission; it does not assert that you personally inspected code you have not inspected.

I used Codex to explore music APIs, implement the interface and backend, debug searches and artwork, compare the app with the course rubric, and run reproducible checks. I supplied the product direction: recommendations should reflect feelings and surroundings, and the interface should resemble a music library. I tested the experience and reported repeated songs, slow location changes and missing covers.

**Suggestion accepted:** I accepted trying ReccoBeats after the API comparison because available audio features better supported the desired vibe matching than title searches alone. The integration still needed explicit regional selection and catalog validation.

**Suggestion rejected or revised:** I rejected background refinement for the classroom demo because location changes needed to feel immediate. We moved the demo to a prepared real catalog with local ranking and kept actual AI discovery in a separate live experience. This trades arbitrary-location/live-data support for predictable demonstration speed. I also revised the initial landing-page design into a music-library layout.

## What surprised me during reliability testing — draft for review

Changing the country did not automatically produce music from that country. I observed repeated recommendations and slow location changes. These reports led to separating catalog retrieval, regional/language preferences and ranking. The fixed current-catalog check now confirms different language selections and stronger energy differences, but those checks still cannot establish whether a person enjoys the songs. Edit this paragraph to reflect what you personally learned from reviewing those results.

## Future improvements

Evaluate actual listener judgments across languages and regions; verify labels with reliable language metadata; test unsupported descriptions; expand the prepared catalog without implying complete geographic coverage; and benchmark live inference latency separately from presentation animations. Keep consent, source attribution and honest fallback behavior as features expand.

## Portfolio reflection — draft for student review

This project shows my interest in building AI features around a concrete user experience. I iterated on search quality, regional relevance, artwork and latency instead of stopping at a working API call. The trade-off between live AI discovery and a predictable local demo showed why a polished interface also needs clear evaluation, limitations and provenance. Review this draft against your own experience before submitting it.
