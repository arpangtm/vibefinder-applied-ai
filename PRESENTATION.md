# VibeFinder presentation and demo runbook

Target duration: 6 minutes. This is a spoken presentation outline with a live app demo, not a slide deck. Review the personal reflection wording before presenting it.

## 0:00–0:40 — The problem and original project

Open the app. Explain: “I started with the Module 3 Music Recommender Simulation. It scored structured preferences against 20 simulated songs. I wanted real music discovery based on how someone describes a moment, with optional surroundings.”

Distinguish inherited retrieval/agent code from the new interface, Codex adapter, real catalog and environmental integration.

## 0:40–1:30 — Show the architecture

Open `diagrams/architecture.mmd` in a Mermaid-capable viewer. Trace the live path: request → retrieved notes and preferences → verified catalog candidates → constrained model ranking → track list → listener review.

Explain: ReccoBeats supplies metadata and audio estimates; Codex interprets and ranks. The model cannot make an invented ID count as a verified catalog recording. Explicit preferences override environmental defaults.

## 1:30–2:50 — Demonstrate actual AI behavior

Open `/live`. Check Codex before the presentation. Use “calm acoustic music for reading,” inspect the actual provider/trace and one track explanation, then open its source link if useful. A live cold request may take tens of seconds. While waiting, explain seed verification and the difference between login status and successful inference.

Show the three recorded live cases in `assets/unit9/live_evidence.jsonl` if a provider is unavailable. Clearly call these recorded actual executions; do not describe a prepared response as a new model call. A warning or fallback should be shown honestly.

## 2:50–4:00 — Demonstrate fast interaction and its trade-off

Open `/`. Choose Kathmandu and a calm request, then Tokyo and an energetic request. Override the language to Hindi in Berlin. Show source information and the warning that weather is a dated snapshot.

Explain that this route ranks locally over 447 prepared real tracks and does not run Codex. The brief loading animation was requested for presentation pacing. The live experience is kept separately for arbitrary descriptions/locations, subject to provider coverage.

## 4:00–5:00 — Show reliability evidence

Run `python -m eval.run_demo_eval`, or show `assets/unit9/demo_eval.txt`. Highlight 10/10 checks, unsupported-location rejection and the calm/energetic energy comparison (0.239 versus 0.861). Show the full-suite log: 156 passing tests.

Explain the limit: technical correctness and feature sensitivity do not prove that a person enjoys the songs. Human music-fit evaluation remains future work.

## 5:00–6:00 — Decisions, limitations and learning

Use personal wording after reviewing `model_card.md`. Ground the discussion in real decisions: accepted ReccoBeats for available features; rejected background refinement for the instant classroom demo; revised the landing layout into a music library.

Discuss language estimates, uneven catalog coverage, subjective weather associations, and the need for listener control. Finish by opening the public repository and pointing to setup instructions and reproducible evidence.

## Before presenting

- Start `python -m src.web --port 8000` and verify both `/` and `/live`.
- Check your own Codex login/allowance; close unrelated requests that might occupy the model slot.
- Keep the recorded evidence available for provider outages.
- Review the personal reflection and replace wording that does not match your experience.
- Rehearse once with a timer; keep the live request wait within the allotted demo section.
