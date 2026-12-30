# FAILURELOOP

> **Current review:** [Film Room](https://github.com/rvsin8/failureloop/tree/ux/replay-dec21) — browser-tested, keyboard-accessible regression replay using synthetic fixture frames. Review commit `38119583`. This is a separate branch; the default source and any hosted release are not replaced.

![FAILURELOOP Inspect workspace with overlapping boxes on a public-domain Grace Hopper portrait and separate missed and extra detection findings](docs/screenshots/failureloop-v9-inspect.jpg)

*The v9 Inspect workspace shows why one example is counted as both a missed detection and an extra detection. These are example detections, not benchmark results.*

Turn a detector mistake into a reviewed, frozen regression suite and a portable comparison that another person can replay.

**Working v0.2.0.** Hosted browser workspace: https://failureloop-ravneet.rvsin8.chatgpt.site

The hosted app uses browser IndexedDB and Canvas transformations. The included local app uses the same React interface against FastAPI, SQLite, pinned Pillow, and a separate persistent worker process. The hosted app does not run Python inference. Browser and Pillow transform pixels are not claimed to be identical; retained PNGs and their SHA-256 hashes identify the actual evidence.

### Recorded-output replay

![Side-by-side Grace Hopper photograph comparison: archived detection present versus deliberately removed; one additional false negative triggers regression](docs/screenshots/recorded-output-plate.svg)

The left panel uses the hash-pinned archived inference output; the right deliberately removes its only above-threshold box. Both retain the existing illustrative label and identical operating point. This is a constructed regression check, not a second model or an accuracy benchmark. Regenerate or verify with `node scripts/recorded-output-plate.mjs --check` (use the command without `--check` to regenerate).

## The problem and the design choice

My basketball shot tracker got me interested in a question bigger than any single detector: when a prediction goes wrong, how do I know the next change actually fixes it? FAILURELOOP is a separate workbench for that problem. It’s not integrated with the shot tracker yet.

**Try it locally:** Load the bundled example, open **Inspect**, send a mismatch to **Review**, then freeze the reviewed examples and compare against a second run. This turns a visual failure into a case someone else can replay.

**Inspect the evidence:** Start with the [acceptance notes](docs/acceptance.md) and [architecture](docs/architecture.md). The browser demo and localhost inference companion are different execution paths. The screenshot shows illustrative detections, not a measured accuracy gain. Source snapshot: the v9 hosted release.

## Start locally

Requires Python 3.12, Node 22.18+ (or Node 24), npm, and GNU make.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
npm ci
make demo
```

Open http://127.0.0.1:8000. `make demo` builds the UI and starts the API plus a separate worker. SQLite migrations are applied on startup. Bind defaults to localhost. Copy `.env.example` settings into your shell if you need a custom data directory. The script does not load `.env` automatically.

`make test` runs standard-library backend tests and Node evaluator tests. To include the independent COCO reference check, install `requirements-dev.txt` and run `PYTHONPATH=apps/api python -m pytest tests -q`. `make build` runs the production build. For a single local acceptance command after the locked installs, run `make verify`: backend and evaluator tests, explicit TypeScript checking, lint, then the static build in sequence. This does not download model weights or run fresh inference. The optional COCO-reference dependency is separate. Lint currently reports warnings (hook dependencies, explicit `any`, and local image elements); a successful run is not a warning-free or browser/GPU release claim.

## The complete loop

1. Load the explicitly labeled synthetic fixture or import an image ZIP and COCO JSON.
2. Inspect scored predictions and ground truth boxes in the failure browser.
3. Review every brightness, blur, and JPEG variation. Press **A** to approve, **R** to reject with a reason, and arrow keys to navigate.
4. Freeze the approved suite. Editing a frozen suite returns a conflict; create a new suite revision.
5. Use the fixture prediction pair or import your own A/B prediction JSON. Both must cover exactly every approved image hash; no detections is `[]`, never a missing key.
6. Compare on the same fixed score and IoU thresholds. Inspect combined, clean, transformed, per-class, and changed-image counts.
7. Download evidence. Extract it into a clean directory and run `python replay.py .`.

The verifier requires the exact exported file-hash set, checks retained PNG coordinate dimensions and frozen class scope, compares findings against recomputed metrics, and verifies configuration operating points and declared hashes. Local API configuration content hashes are independently recomputed; browser metadata hashes are linked but not recomputed across JS/Python numeric encodings. This is consistency/integrity checking, not cryptographic authentication of an untrusted producer. For an end-to-end recorded-output check with the actual local HTTP server and separate worker (not fresh model inference), run `python scripts/live-replay-check.py`.

For a real browser-to-worker replay check, build the project, activate the pinned Python API environment, and run `QA_CHROMIUM_PATH=/path/to/chrome node scripts/local-browser-check.mjs` (omit the variable to use an installed Playwright Chromium). This starts isolated loopback services, imports the public recorded receipt through the UI, rejects unscored variants, freezes, compares the constructed removal and downloads a standalone replay ZIP. It reports app errors separately from the known cosmetic favicon 404. On macOS arm64, a fresh locked npm installation and production build passed after resolving a case-insensitive module-name collision; Chrome 159.0.8154.113 completed all six checks, with standalone replay verifying ten files. This validates imported recorded outputs, not fresh model inference.

The default policy permits no aggregate increase in false negatives or false positives. The UI also lists image-level regressions, which can exist even when aggregate counts pass. Undefined rates display as `—` and remain JSON `null`. Evaluation is at a fixed operating point, **not COCO mAP**.

## Agent-trace regression (offline CLI)

The detector loop remains intact. A separate versioned, standard-library-only
CLI also evaluates **imported categorical decision, action/outcome and
abstract graph-navigation logs**, not executable agents. Freeze a suite with
explicit allowed choices, required outcomes, or a directed graph with start,
goal and step budget. Every baseline and candidate must reference the same
canonical suite SHA-256 and cover exactly those case IDs. Missing observations
are rejected rather than silently counted as passes.

```bash
PYTHONPATH=apps/api python -m failureloop.agent_replay compare \
  examples/agent-trace/suite.json examples/agent-trace/baseline.json \
  examples/agent-trace/candidate.json --export agent-demo-evidence
python agent-demo-evidence/agent_replay.py verify agent-demo-evidence
```

The bundled **constructed** demo intentionally exits **1** with `REGRESSION`:
both runs have one failing case, but the candidate improves an action while
introducing an illegal navigation transition. The regression cannot be
hidden by the improvement. Exit **0** means no *new* case failed (persistent
failures may remain); exit **2** means invalid input, replay, or export.
Export requires a new directory. The portable replay checks the exact file
set and hashes, recomputes all findings and rejects mismatches. As with the
detector bundle, checksums establish consistency, not authorship; use a
trusted checkout's verifier for an evidence bundle from another party:

```bash
PYTHONPATH=apps/api python -m failureloop.agent_replay verify agent-demo-evidence
```

[Versioned JSON schema](packages/contracts/agent-trace-v1.schema.json) and
[contract details](docs/agent-trace-regression.md). This CLI is not integrated
with the detector's browser workspace and does not call model APIs, execute
tools, train a navigation policy, assess free-form reasoning, or establish
real-world agent reliability. Run IDs and provenance are supplied by the
producer; the verifier checks their consistency, not their truth.

## Contract fixture

One drawn image contains a bottle and a cup. A has one correct detection, a duplicate, and a wrong-class cup detection. Exact clean counts:

| Configuration | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| A | 1 | 2 | 1 | 1/3 | 0.50 | 0.40 |
| B | 2 | 0 | 0 | 1.00 | 1.00 | 1.00 |

These are constructed contract outcomes. They do not measure trained-model performance. Approving all six variations produces seven evidence images with the same constructed predictions; counts multiply by seven and rates remain unchanged.

## Real inference

```bash
pip install -r requirements-inference.txt
python scripts/acquire_model.py
PYTHONPATH=apps/api python scripts/real_smoke.py fixtures/grace_hopper.jpg
```

The actual verified run is recorded in `verification/real-inference.json`. Faster R-CNN ResNet50 FPN V2 with COCO_V1 weights detected one person above score 0.50 in the public-domain Grace Hopper photograph. Runtime including model initialization was approximately 3.47 seconds on this CPU environment. This is a single-image adapter smoke test, not an accuracy or speed benchmark. The observed box overlay is in `public/verification/real-inference.png` and the app's Project screen.

The optional detector requirements pin torch 2.9.0 and torchvision 0.24.0. CPU wheels are available from PyTorch's CPU index. Weights are not bundled. Download happens only through the explicit acquisition script. A missing or mismatched weight file produces an actionable dependency error. Exact supported weight SHA-256:

```text
dd69338a24b8d7381807e247652bdc356325bcbaf1cd3e092e00e0a1a58706bf
```

To queue real inference through the API: create a `torchvision` configuration and submit it as `configuration_a` or `configuration_b` in `POST /api/v1/comparisons`. An imported adapter additionally requires its immutable prediction revision ID. Each inference configuration records preprocessing, torch/torchvision versions, device, seed, and weight hash. The local UI exposes prediction imports; native detector configuration is currently API/CLI driven.

## Inputs and safety boundaries

Image ZIP only; labels are a separate COCO file. Supported formats: PNG, JPEG, WebP; one frame; at most 12 MP. Maximum 100 original images per dataset, 25 per suite, six variations plus identity, 200 MiB compressed, 500 MiB expanded, and 10 MiB annotations. Archive traversal, absolute paths, links, nested archives, executable payloads, encrypted entries, out-of-bounds/nonfinite boxes, invalid scores, unknown classes, nonidentity EXIF orientation, crowd/ignored labels, and unresolved identifiers are rejected. EXIF is removed from normalized retained images.

Only selected classes are evaluated; the importer requires exhaustive labels within that scope. Negatives are explicit images with no annotations. Originals and transformed siblings remain in the same split. The first 25 imported originals form the UI-created suite; the API can select any up to 25. User imports default to `discovery`, not a locked research benchmark. Freeze locks evidence; it does not retroactively create a valid train/validation/test protocol.

Local API is intended for a trusted single-user machine. It rejects cross-origin browser mutations and binds to localhost. Do not expose it directly to other users: a hosted Python deployment needs authentication, per-project authorization, HTTPS, private storage, and ingress request-body limits. The published static Site is owner-private and stores evidence only in the visiting browser. Export is needed for backup; browser storage is not a durable shared backend.

## API

All routes are prefixed `/api/v1`. Errors contain `code`, `message`, `details`, `request_id`.

| Method | Route | Purpose |
|---|---|---|
| POST | `/datasets` | Multipart image archive, COCO file, class scope, completeness |
| POST | `/configurations` | Imported or allowed TorchVision configuration |
| POST | `/prediction-imports` | Complete explicit frozen-image coverage |
| POST | `/suites` | Generate a reviewable grouped suite |
| PATCH | `/variants/{id}` | Approve or reject with a revision guard |
| POST | `/suites/{id}/freeze` | Freeze after every variation has been reviewed |
| POST | `/comparisons` | Queue work; requires `Idempotency-Key` |
| GET | `/jobs/{id}` | Job status, counts, errors, completed result |
| POST | `/jobs/{id}/cancel` | Cooperative cancellation after current item |
| GET | `/comparisons/{id}/export` | Replayable completed evidence ZIP |

`POST /demo`, `POST /demo-predictions`, `GET /state`, and `GET /health` support the local UI. Open `/docs` locally for the live API description. `packages/contracts/prediction-import.schema.json` documents the external prediction format; image bounds and exact coverage require semantic validation in addition to this schema.

## Repository

```text
apps/web/                  Next.js App Router, TypeScript, Canvas UI and browser persistence
apps/api/failureloop/       API, SQLite store, image validation, transforms, worker
packages/eval/engine.ts     Pure browser evaluator
packages/contracts/        Versioned input schema
tests/                     Math, imports, persistence, API, replay, reference checks
fixtures/                  Permitted real sample
public/replay/             Portable standard-library replay source
verification/              Recorded actual inference and validation evidence
docs/                      Architecture and acceptance status
```

## Research and release limits

No model training, generated objects, crop/rotation geometry changes, video, segmentation, learned world models, cloud Python execution, or team accounts. No user-value pilot or 60-original research benchmark has been run. No uncertainty interval is shown for the tiny fixture/smoke test. There is no claim of demand, willingness to pay, representative accuracy, or superiority to FiftyOne.

Reference agreement is tested against `pycocotools` on simple noncrowd, nonignored, classwise IoU 0.50 cases. COCO area ranges, max-detection truncation, ignored/crowd handling, and mAP sweeps are outside this release's matching contract. Stable tie-breaks are explicit string identifiers in FAILURELOOP.

## Sources and attribution

- [TorchVision Faster R-CNN V2 / COCO_V1 documentation](https://docs.pytorch.org/vision/master/models/generated/torchvision.models.detection.fasterrcnn_resnet50_fpn_v2.html).
- [FiftyOne detection evaluation documentation](https://docs.voxel51.com/user_guide/evaluation/detections.html).
- [U.S. Navy Grace Hopper portrait record](https://www.history.navy.mil/content/history/nhhc/search.html?q=grace+hopper): James S. Davis, January 20, 1984; public-domain government photograph. Bundled bytes were obtained from Matplotlib's permitted sample data.
- Synthetic fixture artwork and constructed predictions were created for this project.

## Next.js shipping update

The interface uses Next.js 16.4.5 App Router with a production static export. The published workbench performs imports, review, immutable freezing, A/B evaluation, backup/restore and replayable exports in the browser. Theme choice and workspace data persist on the device. Frozen snapshots are retained in IndexedDB, and JSON backups can be restored with image and suite checksum validation. Navigation supports browser history and section links. Action submission is serialized, and a Next.js error boundary provides recovery. The Python FastAPI companion remains the real-inference and durable-job service; it is not running in the static hosted app. Do not treat browser-local storage as cross-device cloud persistence.
