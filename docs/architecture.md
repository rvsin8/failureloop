# ADR 001 — Local inference and portable evidence

Status: accepted, 2026-11-08.

The proposal specifies Python inference and a React interface. The private Site runtime cannot execute PyTorch, so delivery has two explicit modes: a self-contained browser workbench and the complete localhost Python companion. A single React UI detects the local API health endpoint. When present, import, review, freeze, job execution, and export use actual HTTP APIs. Otherwise those workflows run in the browser using IndexedDB and the pure TypeScript evaluator.

The metric contract is implemented in pure Python and TypeScript with the same engine version. Exact fixture parity is tested across processes. Python replay is bundled with every browser and API export and uses only the standard library. Retained image bytes, labels, frozen review manifest, predictions, configuration, and file hashes define evaluated evidence. Hashes establish content consistency; they are not signatures of a trusted third party.

SQLite WAL transactions protect revision guards and job claims. A worker runs in its own process, claims one job with a renewable lease, and commits per-image results with a uniqueness constraint. Expired leases are reclaimable. Imported prediction revisions are never substituted through the model cache. TorchVision cache identity is image hash plus complete immutable configuration hash. Cancellation is cooperative between items. A wall limit marks a job partial, never PASS. Finished jobs and imports persist across process restart.

The current migration is embedded in `store.py` and recorded in `schema_migrations`. This release uses record payloads for immutable domain records and explicit relational constraints for the queue/cache. Future schema changes need numbered migrations, rather than changing the first migration in place.

Local transforms use Pillow 13.0.0: RGB normalization; one photometric operation; PNG output. JPEG uses quality 35/70, subsampling 2, optimize false before decoding back to PNG. Browser equivalents use RGB multiplication, Canvas blur, and its JPEG encoder. Cross-renderer equality is intentionally not claimed; manifests record the renderer and retained hashes. No transformation changes coordinate geometry. Siblings inherit the original split.

The browser path computes comparisons synchronously after validating a bounded suite. Its completed evidence is persisted atomically, but it is not the durable leased inference queue. A browser interruption marks the run partial on load; re-run the frozen comparison. Python is the recovery-capable inference path.

The UI offers local prediction imports. The native TorchVision adapter is configured through API/CLI in v0.1.0. This keeps unavailable inference out of the hosted UI. An observed real CPU run and box overlay are included separately from the deliberately constructed contract fixture.

No auth service is embedded in the Python companion. It binds to localhost, accepts same-origin browser writes, and serves no broad CORS policy. The Site itself remains owner-private. Authentication, authorization, ingress rate/body limits, and private server storage are prerequisites for exposing the Python app remotely.
