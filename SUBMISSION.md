# Unit 9 submission checklist

Audited against [the project requirements](https://courses.codepath.org/courses/ai110/unit/9#!projects) and [the Project 4 grading rubric](https://courses.codepath.org/courses/ai110/pages/grading#heading-project-4-applied-ai-system), read while signed in on December 1, 2026. This is a preparation record, not an official grade or course submission.

## Required rubric evidence

| Rubric category (3 points each) | Reviewable evidence | Preparation status |
|---|---|---|
| Base project and original scope | README: Original project and new work | Present; inherited/new components distinguished |
| Substantial integrated AI feature | `/live`; `src/codex_planner.py`, `src/reccobeats.py`; three actual live runs | Functional smoke evidence: 3/3, Codex planning and ranking verified |
| System architecture | `diagrams/architecture.mmd`, `diagrams/instant_demo.mmd` | Mermaid source covers actual routes, services, testing and listener review |
| End-to-end demonstration | README command blocks; three local and three live input/output examples | Current evidence present |
| Reliability / evaluation / guardrails | `eval/run_demo_eval.py`, `eval/capture_live_evidence.py`, tests and README behavior table | 10/10 current catalog checks; 156 tests passed |
| README and setup | README install/run/test steps, dependencies, authentication, trade-offs and examples | Updated |
| AI collaboration and system design reflection | `model_card.md` | Evidence-grounded personal draft; student review required |

Do not claim a guaranteed score. The grader decides whether the evidence meets each point.

## Repository and presentation

- Public repository target: https://github.com/arpangtm/vibefinder-applied-ai
- New work should be committed in meaningful implementation, demo/evaluation and documentation commits; inherited history is retained.
- `PRESENTATION.md` provides a timed 5–7 minute spoken presentation and app-demo plan. Rehearsal and delivery remain the student's task.
- Portfolio reflection is drafted in `model_card.md`; review it in your own voice.
- Text execution evidence is included. A Loom walkthrough is optional, not required for grading.
- No deployment is required by the inspected rubric. This prototype is local and uses each runner's own Codex account.
- No course submission has been performed. The student must submit the repository through CodePath.

## Before submitting — student actions

1. Read `model_card.md`; confirm or edit the AI collaboration, accepted/revised suggestions, testing surprise and portfolio reflection. Remove draft-review notices only after reviewing them.
2. Run the app and inspect the recommendations yourself. If adding human satisfaction claims, record actual input, criteria and judgments in a markdown table or structured JSON; no such ratings have been invented.
3. Follow the README on your presentation machine and rehearse the timed demo. Use recorded live evidence if a provider is unavailable and identify it as recorded evidence.
4. Confirm the public repository has the final files and then submit that URL in CodePath. Check the course portal for deadline/late-submission policy; this preparation does not change a deadline.

## Optional stretch evidence — no automatic points claimed

| Stretch | Current evidence / qualification |
|---|---|
| Evaluation script | New current-catalog harness prints 10/10 summary; opt-in live smoke script prints structured summary |
| Agent workflow | Actual live traces linked in `ai_interactions.md`; planning, retrieval/catalog verification and ranking are integrated. Historical critique/revision traces are explicitly inherited |
| Multi-source retrieval | Notes plus catalog/environment integration documented; no fresh controlled quality comparison of retrieval sources was performed |
| Specialization | Structured schemas constrain output. No baseline-versus-specialized quality benchmark is claimed |

## Scope of the evidence

Tests and live smoke checks demonstrate selected technical behaviors. They do not establish general recommendation quality, nationality, verified lyrics language or listener enjoyment. Prepared weather is a dated snapshot. The demo's 2.4-second animation is presentation delay, separate from ranking time.
