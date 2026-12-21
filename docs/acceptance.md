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
