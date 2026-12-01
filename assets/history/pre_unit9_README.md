# VibeFinder · Instant Demo

The default home page and location console now use a prepared local catalog. Open `/` for the music player-style UI or `/test` for the instant location console. The earlier network-backed app remains at `/live` and `/live-test`.

The demo contains 447 real ReccoBeats recordings: 80 estimated Nepali, 55 Hindi, 80 Japanese, 80 Portuguese, 80 German, 60 English and 12 instrumental tracks. Language/genre labels are prepared estimates; lyrics are not independently verified. Music metadata and audio features come from real API responses. Every result is ranked on demand, rather than a stored playlist.

The browser loads local data once. Changing location, language or vibe then runs text/audio-feature scoring entirely in the browser, with no external API requests, hosted model calls, or background refinements. Weather is an actual dated snapshot captured during preparation. Current local time and season are computed on each selection. This demo uses deterministic local matching; it does not claim to run a generative AI model at presentation time. Codex was used during data preparation.

Benchmark on the prepared catalog: 200 local ranking runs, median about 0.7 ms, p95 about 1.0 ms, worst about 13 ms before DOM rendering. See the instant-demo section below for local JSON endpoints and algorithm details.

---

Earlier live-mode implementation notes follow.

# Current app: ReccoBeats + Codex

The default catalog is now ReccoBeats, with no new API key or account required for the public endpoints used. Run `python3 -B -m src.web --port 8000` and open http://127.0.0.1:8000/ (location console: /test).

Regional discovery accepts any detected country code, rather than relying on Nepal's special tags and saved MusicBrainz recordings. Codex proposes regional seeds; ReccoBeats checks their real titles and credited artists, with native-script / Romanized aliases and separate artist-discography lookup. Ambiguous artist names without a matching title are omitted. Artist origin and lyrics language are not provided by ReccoBeats: regional associations remain explicitly labeled AI suggestions. Market availability is never treated as origin evidence. Roughly three of five picks are regional when enough catalog matches exist; otherwise the response reports the shortfall.

The recommendation endpoint uses ReccoBeats seed recommendations with energy/valence/acousticness preferences, exposes available provider audio features, then uses Codex for semantic ranking. Source fit scores remain heuristic judgments. Suitable cached country candidates avoid another model discovery call on repeat visits; incompatible/new preferences can trigger fresh discovery. Cached metadata never stores prompts, listener coordinates, user requests or fit judgments. Rules mode never silently invokes Codex and can use saved regional candidates; first-time regional discovery requires Codex. New countries and songs remain subject to provider/model availability and catalog coverage.

The UI displays Energy and Acoustic columns from actual API features, and lazily resolves artwork through Spotify's public oEmbed metadata (no Spotify Web API token). Playback remains an external Spotify link. MusicBrainz is retained only as an explicit legacy catalog via `catalog: "musicbrainz"`; the simulated coursework catalog remains `catalog: "local"`.

Live checks: India, Japan, Brazil, Nepal and Germany each returned three regional picks with Codex. Japan required native-script/Romanized alias handling. The architecture has no per-country artist/song pools; saved evidence contains public provider responses, not a catalog of invented songs. A country association suggested by AI is not independent geographic verification.

---

Earlier implementation notes and coursework documentation follow; references to MusicBrainz as the default describe the previous version.

# VibeFinder — MusicBrainz discovery

A local music app with track rows, Vibe/Search modes, saved tracks, automatic surroundings, and a separate location test console. **The live browser catalog now uses MusicBrainz**, replacing iTunes and the three fixed artist pools.

## Base project

This extends the Module 3 **Music Recommender Simulation**, `ai110-module3show-musicrecommendersimulation-starter`. The base project loads songs with genre, mood, energy, tempo, valence, danceability, and acousticness, then compares those features with a listener preference dictionary. It returns ranked songs with scoring explanations.

The source repository already included retrieval, an optional Gemini planner, rules, guardrails, and an agent that critiques rankings. This extension adds the music-library interface, location/weather integration, environment-based discovery, subscription-backed Codex interpretation/ranking, live MusicBrainz retrieval, and reliability tests. The original 20 simulated tracks remain for inherited CLI and deterministic regression tests only. Earlier source documents are archived in `assets/base_README.md` and `assets/base_model_card.md`.

## Run

Python 3.9+; the web app uses the standard library.

```bash
cd /Users/arpangautam/Code/vibefinder-applied-ai
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.web
```

- App: **http://127.0.0.1:8000/**
- Location test console: **http://127.0.0.1:8000/test**
- Alternate port: `python -m src.web --port 8001`

**Search** accepts a title, artist, `title by artist`, or a combined query such as `Blinding Lights The Weeknd`. **Vibe** interprets a musical request and discovers recordings through community tags. Select a track to inspect its reason and open its MusicBrainz recording page. MusicBrainz does not supply audio playback or preview clips; the UI does not pretend it does.

## Automatic surroundings

The app starts with device time. Click **Enable location** once and grant browser permission to calculate weather, temperature, location-local time, and meteorological season. Existing permission grants are reused on later visits. Context refreshes in the background every ten minutes while the page is visible and before searches. Weather and season are not entered in the main UI; season is omitted when the hemisphere is unknown.

Coordinates are rounded to two decimal places before being sent to the loopback server and Open-Meteo. This remains location information. No coordinates go to MusicBrainz or the model. Location denial or weather failure leaves discovery available with device time and the listener's request.

## APIs and model

| Purpose | Provider | Credentials |
|---|---|---|
| Real recordings, artist credits, releases, duration, community tags | MusicBrainz API | No key for public noncommercial reads |
| Weather and timezone | Open-Meteo | No key for this noncommercial demo |
| City resolution in the test console | Open-Meteo Geocoding | No key |
| Language interpretation and real-track reranking | Installed Codex CLI | Existing ChatGPT/Codex login |
| Optional legacy preference planner | Google Gemini | `GEMINI_API_KEY` and `google-genai` |

MusicBrainz requires a meaningful User-Agent and at most one request per second. The adapter serializes requests with at least 1.1 seconds between starts, caches successful responses in memory for 30 minutes, and performs one bounded retry for 429/503 while respecting short Retry-After values. You can override `MUSICBRAINZ_USER_AGENT` with an application identifier and your project contact URL. [API documentation](https://musicbrainz.org/doc/MusicBrainz_API).

Codex is installed and signed in with ChatGPT on the current machine. The app invokes `codex exec` with schema-constrained output, read-only sandboxing, disabled application tools, ignored user configuration, and ephemeral sessions in temporary folders. It reuses the CLI's saved login without reading/exporting auth credentials. Model failures visibly fall back to tag retrieval. `VIBEFINDER_CODEX_MODEL` optionally selects a model; otherwise the CLI default applies. This consumes subscription allowance and is intended for local personal use, not a public shared-account proxy. [Codex authentication](https://developers.openai.com/codex/auth).

Initial background mixes use offline rules to avoid model allowance consumption. The location console explicitly selects Codex or Offline, and the live location endpoint defaults to Codex; its deterministic local-catalog path defaults to rules. Selecting Codex for a Vibe search adds semantic reranking. Gemini currently interprets preferences only; its results use the same labeled tag-ranking fallback.

## How location changes discovery

The previous implementation reduced requests to three fixed artist pools. That logic is removed.

1. Interpret the listener's genre/mood/energy preferences.
2. Derive weighted tag targets from explicit preferences plus weather, time, season, and temperature. Explicit mood/genre tags have higher weights than context defaults.
3. Query MusicBrainz's recording index using tag fields, not vibe words in song titles or fixed artist names.
4. Normalize and deduplicate MusicBrainz recording IDs and artist credits; retain real source links and community tags.
5. Rank by returned-tag alignment and artist diversity in offline mode, or ask Codex to rank only the supplied MusicBrainz candidates with the coarse environment included.
6. Reject invented IDs and invalid model scores. Expose queries, tag weights, actual provider, and limitations in the trace.

Different surroundings can produce different queries and rankings. Similar surroundings and explicit tastes can still produce overlapping recommendations; location alone is not a reason to force unrelated songs. Weather-to-music associations are subjective, inspectable heuristics. MusicBrainz does not provide measured mood, energy, tempo, or acousticness here. Those values are not fabricated for real recordings, and model fit is a judgment rather than a measured audio feature or enjoyment probability.

MusicBrainz tags can be sparse, inconsistent, or wrong. The search API is a metadata service, not a ready-made music recommender. Results may include niche recordings or mixes. When a broad search fails before producing any candidates, one bounded single-tag query is attempted through the same rate-limited MusicBrainz client. A successful narrower result is labeled. An intermittent service failure is reported rather than replacing the catalog or retaining old results as if they were new.

## Test endpoints

```bash
curl -s http://127.0.0.1:8000/api/test/location \
  -H 'Content-Type: application/json' \
  -d '{"location":"Chicago, US"}'

curl -s http://127.0.0.1:8000/api/test/location \
  -H 'Content-Type: application/json' \
  -d '{"latitude":-33.87,"longitude":151.21,"request":"music for right now","provider":"rules"}'
```

`POST /api/test/location` returns `{environment, recommendation}` with fetched weather, local time, season, and MusicBrainz tracks. The web console accepts a city or coordinate pair and an explicit model choice. Codex tests use subscription allowance; Offline tests only community-tag ranking. `POST /api/context` returns surroundings only. `POST /api/recommend` accepts `{request, search_mode, provider, context}`; a `coordinates` object can resolve context on the server. `GET /api/library` loads a general tag-based MusicBrainz collection. `GET /api/status` reports model configuration without exposing credentials.

Invalid input returns 400. Provider failure returns 502 with a readable message. A partial MusicBrainz result can be returned with a warning if a later query fails. Add `"catalog":"local"` to POST requests only for the inherited simulated-catalog regression path.

## Architecture

Source: `diagrams/architecture.mmd`.

```mermaid
flowchart TD
    UI[Music app: Vibe or Search] --> S[Loopback server]
    L[Browser permission or location test console] --> W[Open-Meteo weather and timezone]
    W --> E[Local time, season and coarse environment]
    E --> S
    S --> Q{Mode}
    Q -->|Search| F[Escaped recording and artist query]
    Q -->|Vibe| P[Guardrails, notes retrieval and preference planning]
    P --> T[Weighted context and preference tags]
    T --> M[MusicBrainz recording search]
    F --> M
    M --> V[Normalize IDs, credits, tags and deduplicate]
    V --> R[Tag alignment or Codex candidate reranking]
    R --> O[Track list, source links, reasons and trace]
    O --> H[Listener review]
    R --> TEST[Tests and context comparison]
```

## Verification and actual examples

```bash
python -m pytest -q
python -m eval.run_eval
python -m eval.run_context_eval
```

**100 tests pass**, covering search-field construction and escaping, metadata normalization, context-sensitive queries, caching, busy-service retry, invented-ID rejection, model fallback, and the inherited scorer/guardrails. The original regression evaluation remains 17/17, with 7 repeatable context cases using the simulated base catalog. Current logs are in `assets/musicbrainz_test_output.txt`, `assets/musicbrainz_base_eval_output.txt`, and `assets/musicbrainz_base_context_eval_output.txt`.

Actual live MusicBrainz title search:

```text
Input: Blinding Lights by The Weeknd
Result: Blinding Lights — The Weeknd
MusicBrainz recording ID: 1227659f-a933-4549-8fc4-d839b4cd3d45
```

Actual live offline context comparison, same request `music for right now`:

```text
Rain, winter, night, 2°C:
Cherry Blossom Girl (Simian Mobile Disco mix) — Air
Bossa me mucho — Willy Astor
Dragonfly Across an Ancient Sky — Helios
Jonathan and Rob — The Boats
Celebration IX — Sufjan Stevens
```

```text
Clear, summer, afternoon, 32°C:
Analógico Brasil — Kishi Bashi
Do You Really Want to Rescue Me, Part 1 — Elsie Mae
Gratuitous Theft in the Rain — Rehash
Lilliputian Chop — Kishi Bashi feat. Augie Bello
Make Believe — Kishi Bashi feat. Linqua Franqa

Top-five ID overlap between these two runs: 0/5.
```

These prove retrieval changed for two different contexts, not that every location deserves a unique playlist or that the songs are subjectively ideal. One sunny-context query failed with a transient 503; its successful first-query candidates were retained with a warning. Raw outputs are in `assets/musicbrainz_context_live_evidence.json`. Initial service failures and the successful title search are recorded in `assets/musicbrainz_live_evidence.json`. Context query plans are in `assets/musicbrainz_context_queries.json`.

## Remaining work and limitations

Human judgments of music fit have not been fabricated. Review live results yourself and record feedback in `assets/`. MusicBrainz is currently intermittently busy; retries and caching mitigate but cannot guarantee availability. Album covers are loaded from Cover Art Archive using MusicBrainz release-group/release IDs, with alternate-edition attempts and initials when all candidates are missing or fail. No full-song audio or previews are integrated. Saved track metadata stays in browser local storage; queries/caches stay in memory, subject to each external provider's own handling. The original CLI retains its local logging behavior.

Complete the personal reflection prompts in `model_card.md`, connect a new public GitHub repository, make meaningful commits, and prepare the required 5–7 minute Week 8 presentation. The original project is untouched; this copy retains its history with no remote configured. Nothing has been published or submitted.

The first Chicago/Sydney browser comparison in Offline mode returned the same five tracks despite distinct query plans. This is a documented limitation of broad community tags and offline ranking. It must not be presented as successful taste personalization. The console now exposes its model choice instead of silently testing Offline while the main Vibe interface selects Codex.

A subsequent actual location-endpoint test explicitly used Codex for both cities. Chicago returned Tokyo Love Story (Kishi Bashi), Done With You (Omar Apollo), Do You Really Want to Rescue Me Part 1 (Elsie Mae), Crush (Lola Young), and Home Again (Michael Kiwanuka). Sydney returned Tokyo Love Story (Kishi Bashi), It’s Your Thing (The Isley Brothers), You Say It (Al Green), You’ve Been Gone Too Long (Ann Sexton and the Soul Masters), and Call Me Super Bad (James Brown). Exact recording names, IDs, context, provider, fit judgments and a partial-service warning are stored in `assets/musicbrainz_codex_city_evidence.json`. Top-five overlap was **1/5**, versus **5/5 in the earlier Offline comparison**. This is evidence for two actual runs, not a general quality benchmark.


Reliability checks: Both music pages offer Check Codex, which makes a fresh model request using the saved CLI login. Signing in and successful inference are reported separately. POST /api/model/check accepts {}. The location console shows weather first; a catalog failure no longer hides resolved surroundings. POST /api/test/location likewise preserves its environment and reports catalog_error if music lookup fails.

MusicBrainz metadata is retained in .cache/musicbrainz-recordings.json (ignored by Git), with no prompts, queries, locations or model fit judgments. Earlier saved MusicBrainz execution evidence seeds the index. During a provider outage, only matching cached recordings are returned, explicitly labeled cached; unknown titles can remain unavailable. A 60-second cooldown avoids repeatedly hammering a failing provider. New results still require MusicBrainz. Title lookup does not require weather or a model call.


Regional discovery (November 30, 2026): Location now carries a coarse country code separately from weather. City tests retain Open-Meteo's country; browser coordinates use a cached, serialized country-level OpenStreetMap Nominatim reverse lookup. Raw coordinates are not sent to Codex or persisted. Failure to resolve country preserves weather and global discovery. OSM attribution appears on both pages.

The automatic mix targets roughly 60% regional candidates (3 of 5), discovered dynamically from MusicBrainz artist-country and regional community tags, then real recording IDs. It respects genre exclusions and explicit language requests override automatic location boosting. The regional control offers Automatic regional blend, Global discovery and Nepali discovery. Artist association does not certify lyrics language; the response and UI disclose that limitation. With no compatible regional candidates, the app explains its global fallback. Regional evidence persists with public metadata, without user locations or model fit judgments. The Nepal evidence file contains 31 actual fetched recordings, all from Nepathya in this validation; this is limited coverage, not a comprehensive Nepali catalog. Both model picks and metadata-only regional additions retain their actual explanation; model fit is never invented for an added recording.

API comparison checked November 30, 2026, using the requested Reddit thread as leads, then provider documentation and read-only calls:

- ReccoBeats: the provider advertises free API access. Live unauthenticated title searches returned Hataarindai, Bataasindai by Sajjan Raj Vaidya and Resham credited to Nepathya. The former's audio-feature endpoint returned energy, acousticness, tempo and valence, and a seeded recommendation call succeeded. Its recommendations also included non-Nepali artists, so our regional selection would still be needed. Documented limits are internal rather than a guaranteed numeric free allowance. Recommended next evaluation for vibe features; not integrated or substituted into the current catalog. https://reccobeats.com/ https://reccobeats.com/docs/apis/get-recommendation https://reccobeats.com/docs/documentation/rate-limiting
- YouTube Data API: account, Cloud project and API key required. Current Google documentation lists 100 search.list calls/day, with a separate 10,000-unit/day allocation for other methods. Candidate for official music-video discovery and authorized embedded playback, not measured song mood features. Nepali coverage has not been benchmarked with an authenticated API call here. https://developers.google.com/youtube/data/getting-started https://developers.google.com/youtube/data/determine_quota_cost
- Discogs: relevant for release/artist metadata, not a dedicated vibe recommender. Official developer documentation was blocked (403) during this check, so current numeric limits and new-account setup were not independently verified; do not rely on old Reddit limits. https://www.discogs.com/developers
- Spotify: development mode currently requires Premium for the app owner and allows up to five authenticated users. New applications cannot use the formerly public recommendation/audio-feature endpoints. Not recommended as our free recommendation backend. https://developer.spotify.com/documentation/web-api/concepts/quota-modes https://developer.spotify.com/blog/2024-11-27-changes-to-the-web-api
- Last.fm: official November 26 update says new keys and non-scrobbling methods require Pro from December 1, 2026. It is not a suitable free metadata/recommendation choice for this new project. https://support.last.fm/t/api-update-pro-will-not-be-required-to-use-scrobbling-methods/121188

Original discussion: https://www.reddit.com/r/react/comments/14oux5p/good_api_for_a_music_application/ . Audjust and snippet-analysis suggestions operate on uploaded audio rather than supplying a searchable Nepali catalog, so they do not solve the current discovery problem.

- Audius: official SDK docs list a free plan of 10 requests/second and 500,000 requests/month. Useful for catalog search and streaming content uploaded to Audius; no claim of comprehensive Nepali mainstream coverage, and no live coverage benchmark was performed here. https://docs.audius.co/sdk/ https://docs.audius.co/api/

## Instant demo mode

The home page `/` and location console `/test` now run locally from a prepared catalog. `/live` and `/live-test` preserve the earlier network-backed experience. No API keys are needed while presenting the instant demo.

Five prepared locations are Kathmandu, Mumbai, Tokyo, Rio de Janeiro and Berlin. The browser downloads the catalog once from the local server, then recomputes recommendations on every location, language or vibe change. There are no background refinements or live model calls. Saved artwork is served locally. Weather observations are clearly dated snapshots; local time and meteorological season are calculated now using each location's timezone and hemisphere. Unsupported locations are explicitly rejected by the demo JSON endpoints.

The local ranker combines audio-feature distance (energy, valence and acousticness), common mood/activity synonyms, prepared genre tags, a language preference and artist variety. The default mix targets three tracks in the prepared location's language and two for variety. An explicit language preference restricts results to that language. This is deterministic text and audio-feature matching, not a running generative model or a general-purpose language model. Preparation uses real ReccoBeats metadata/audio estimates and Codex-assisted language/genre estimates; known song-identity samples are reviewed. Language and genre labels remain estimates, and lyrics have not been independently verified. The mappings are demo preferences, not claims that a city has only one language or that the listener speaks it.

Local JSON endpoints: `GET /api/demo/bootstrap`, `POST /api/demo/context`, `POST /api/demo/recommend`, `POST /api/demo/test/location`. Example: `{"location":"Tokyo, Japan","request":"calm acoustic music","language":"auto"}`. The browser and server versions are regression-tested to produce the same ranked IDs. Ranking scores are heuristic match scores, not enjoyment probabilities.
