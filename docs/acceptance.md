# v0.1.0 acceptance evidence

Verified November 8, 2026. This is working software with the limits below, not a completed research validation or a claim of university endorsement.

| Criterion | Evidence | Status |
|---|---|---|
| FL01 mathematical matching | Python and TypeScript exact fixtures, duplicates, wrong class, empty inputs, tie breaks, continuous IoU boundary; Python/TypeScript parity | Passed |
| FL02 provenance | Frozen mutation rejection, guarded revisions, new suite preserving old frozen hash; draft revision history retained in SQLite | Passed |
| FL03 validation | Box/score bounds, EXIF orientation, crowd labels, unknown IDs, traversal/payload types, oversized pixels, metadata removal, explicit negatives | Passed for tested cases |
| FL04 transformations | Six pinned-Pillow operations regenerate identical retained bytes and preserve size/boxes | Passed locally; browser Canvas renderer is a separately recorded implementation |
| FL05 fair comparison | Frozen hash/configuration checks, exact prediction coverage, same operating point | Passed |
| FL06 recovery | Stop worker after one committed result, expire/reclaim lease, finish 14 unique items with unchanged metrics; cancellation | Passed |
| FL07 replay | Actual browser-generated ZIP replayed in a clean directory with Python standard library; API-generated bundle replay/tamper detection | Passed |
| FL08 browser journey | Live browser inspected fixture, excluded one variation with a reason, approved five, froze six-image suite, compared, downloaded evidence; actual API journey independently tested | Passed review-to-export; additional browser file-chooser import check interrupted by shared preview replacement and remains unverified |
| FL09 real detector | Actual TorchVision 0.24.0 / torch 2.9.0 CPU inference with recorded COCO_V1 weights on public-domain sample; observed boxes rendered in Project report | Passed adapter smoke test |

`PYTHONPATH=/tmp/failureloop-qa:apps/api python -m pytest tests -q`: **40 passed**, including pycocotools comparison on four supported cases. One upstream FastAPI TestClient deprecation warning is present. `npm test`: **9 passed**. `npm run build`: TypeScript check and Vite production bundle passed.

Browser desktop review was inspected around 1348 CSS pixels. Narrow layouts were checked at 454 and 340 CSS pixels through browser zoom; no horizontal document overflow. This is responsive-layout verification, not testing on physical iOS/Android hardware. The hosted private URL was verified as deployed and showed the expected owner sign-in gate in the unauthenticated test browser; interactive checks used the local preview of the same source.

Actual inference: 3.4727 seconds including initial model construction, five returned `person` detections, one above score 0.50 at 0.9995223. This score is not a probability of correctness. No accuracy benchmark was run on this one sample.

Browser evidence replay: suite `84faa2cce24506262d14ef17401d952453ca8fb2115b53709d57bf760abb3247`, six approved images and one documented QA exclusion; A counts 6/12/6, B counts 12/0/0, F1 0.40/1.00, 15 files hash-verified. `verification/browser-replay.json` retains the observed replay output. The included `examples/fixture-evidence/` contains a separate all-approved API-generated bundle with clean-slice A counts 1/2/1 and B 2/0/0.

Remaining scope: native detector configuration is API/CLI driven, browser transformations use a different renderer from Pillow, browser storage is local to each visitor, the Python service is localhost-only without multiuser authentication, no 60-original benchmark or three-developer user-value pilot has been run, and no representative performance or business-demand claim is made. There is no recorded video; the source includes written reproduction commands and actual retained inference/replay evidence.

## December 29, 2026 — durable comparison regression

The earlier integration and real-inference record above is unchanged. A fresh
source checkout reproduced an expired-lease race: the first worker could mark
a job failed after a second worker had claimed it. The queue now fences every
item and terminal write with the claim epoch, and cancellation is transactional.
A cancelled or incomplete comparison cannot be exported as a passed result.
Completed results cannot be resurrected by a late cancel request.

Native inference filters output by the requested class scope. Its cache now
includes that scope as well as model configuration, so a one-class run cannot
silently supply detections to a broader run. A version-1 database can be opened
and migrated without deleting any job; already completed historical evidence is
not rewritten. Stop existing API and worker processes before upgrading. Re-run
any legacy native comparison if its cache provenance was uncertain.

Six new regressions cover stale-worker rejection and resumption, cancellation
during item writes and aggregate completion through the actual API, success
before complete coverage, the literal v1 migration, and class-set-safe cached
predictions (including reversed class order). The detector adapter is stubbed
only in the cache-scope test; this is not a new real detector benchmark.

Verification on Python 3.12.16, SQLite 3.55.0, Pillow 13.0.0, FastAPI 0.141.1,
Pydantic 2.13.4 and pinned pycocotools 2.0.10: all 46 tests passed, including
Python/TypeScript exact fixture parity and the independent COCO reference check.

```sh
scratch=$(mktemp -d)
FAILURELOOP_DATA="$scratch" PYTHONPATH=apps/api \
  python -m unittest discover -s tests -p 'test_*.py' -v
```

Install the locked runtime and `requirements-dev.txt` first. The run creates
only isolated synthetic records; no new model weights, benchmark footage,
private user inputs or hosted deployment were used.

## December 29, 2026 — localhost authority regression

Before this fix, a local TestClient request with an untrusted Host and matching
Origin could create a dataset (HTTP 200). The API now checks for exactly one
loopback Host before trusting the Origin comparison. Two added API tests
exercise untrusted and ambiguous authorities, invalid ports, null/multiple
Origins, all supported loopback address forms, and command-line clients
without an Origin. The rejected mutation leaves the synthetic dataset store
empty. All 48 tests passed with the same pinned CPU API and COCO reference
environment. The API remains a localhost-only single-user companion; this does not
establish security for an internet-exposed deployment.

## December 29, 2026 — real recorded-output pipeline check

The hash-pinned Grace Hopper photograph and five actual COCO_V1 person
predictions in the original inference receipt now pass through the real
multipart import, review/freeze, prediction import, persisted comparison
worker, evidence ZIP export, and independent replay without requiring
TorchVision. At the fixed 0.50 score/IoU operating point, identical archived
outputs produce a PASS control; deliberately deleting the one high-confidence
detection produces REGRESSION with one additional false negative. Both bundles
preserve their exact prediction records on replay. Six generated variants
are explicitly rejected because no recorded inference is available for them.

The one bounding box is the illustrative label already shipped in the browser
example. The constructed deletion is a test fixture, not a second model.
There is no new inference, independent annotation, generalization benchmark,
or detector accuracy claim.

The full Python regression suite passed all 49 tests, including the pinned
COCO reference check. Replay only this gate (after installing the normal
locked API requirements):

```sh
scratch=$(mktemp -d)
FAILURELOOP_DATA="$scratch" PYTHONPATH=apps/api \
  python -m unittest discover -s tests -p 'test_recorded_adapter.py' -v
```

## December 30, 2026 — standalone categorical agent trace replay

Baseline source: `d3f46ffdfeb658fa449ae4c26c7fd0b47306ef33` plus this isolated review patch. Linux x86_64, Python 3.12.16, Node 24.24.0, FastAPI 0.141.1, Pydantic 2.13.4, Pillow 13.0.0, Uvicorn 0.52.1, HTTPX 0.28.1 and pinned pycocotools 2.0.10. All 75 backend tests passed, including independent COCO supported-subset agreement, original archive replay, 13 agent trace tests, and three detector runtime/weight validation tests.

- New independent CLI implements a frozen suite of categorical decisions, actions with observed outcomes and graph-navigation traces. Actual execution of two tiny constructed policies produced one stable pass, one improvement, one regression and zero persistent failures, with one failure in each run. The new per-case gate rejects the regression even though aggregate counts tie. The complete portable evidence and standalone replay output are retained in `verification/agent-trace-demo-20261230/` and `verification/agent-trace-replay-20261230.json`. The expected compare and verify exit codes are 1, with `verified:true` for valid evidence. See [contract details](agent-trace-regression.md).
- Actual existing HTTP + separate persistent worker flow passed the archived photo import/review/freeze/compare/export/standalone replay check; deliberately omitting one high-score box changed A TP/FP/FN = 1/0/0 to B = 0/0/1; corrupted bundle rejected. Receipt preserved byte-for-byte; `verification/recorded-http-replay-20261230.json` is the new observed check output, not new inference.
- Tightened the native detector to require the full pinned weight SHA-256 and the recorded runtime/preprocessing metadata before fresh prediction; cached model reuse now checks the current metadata. No claim of GPU, model accuracy or reproduced fresh inference. A bounded 180-second isolated CPU-index installation of torch 2.9.0 and torchvision 0.24.0 timed out while downloading the 184.4 MB torch wheel (exit 124); no weights were fetched and no new detector result was invented.
- New trace support is CLI-only and deliberately does not invoke agents or model APIs. Toy evidence is not a real-world agent benchmark, a representative detector accuracy study, or proof of reliability. The existing browser path and hosted deployment were not modified.

Reproduction commands (after installing the existing locked API and optional COCO reference dependencies):

```sh
PYTHONPATH=apps/api python -m unittest discover -s tests -p 'test_*.py' -v
python scripts/live-replay-check.py
PYTHONPATH=apps/api python examples/agent-trace/run_demo.py --export toy-run-evidence
PYTHONPATH=apps/api python -m failureloop.agent_replay verify toy-run-evidence
```

Observed full-test stdout/stderr SHA-256 `86c2cd2425cc546f4fe038360708776a488f9e9b6c587f476b6bdee72e77b1fc`; native replay JSON SHA-256 `75d3d70065e44d5aceec4aad40c408642d3271239d9c36f59a1f2806ddffb25e`; recorded HTTP check JSON SHA-256 `e862145a4b49fc0d90dd6c40b4ae995a56caa008b741d0ac0de581b151ff296f`.
