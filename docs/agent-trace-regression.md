# Agent-trace regression contract v1

This is a separate offline path in FAILURELOOP. It retains the same freeze,
review, compare and replay philosophy as the detector workflow without forcing
image-matching semantics onto discrete decisions or route logs.

## Input and meaning

- **Suite**: schema version 1, a suite ID, origin, and 1–250 unique cases.
  Choose `constructed` for hand-built cases/traces, or `user_recorded` for
  externally recorded and reviewed evidence. The origin is a producer label,
  not independent certification. A decision oracle lists allowed choices.
  An action oracle lists allowed action labels and one required outcome.
  A navigation oracle supplies a finite directed graph, start, goal and
  maximum transitions. The goal must actually be reachable within the
  budget. These are user-defined acceptance criteria, not learned ground truth.
- **Run**: version, unique run ID, producer ID, same origin, suite hash and
  an observation for every case and no unknown case IDs. The suite hash is
  SHA-256 over sorted-key compact ASCII JSON plus a single LF. Observations
  are categorical IDs or an ordered route. Empty, unknown-node or illegal
  routes are retained and scored as failures. Malformed input is rejected.
- Inputs are limited to 2 MB each. Identifiers are 1–80 ASCII characters
  from letters, digits, dot, underscore and hyphen (first must be
  alphanumeric). Navigation has at most 250 nodes, 2,000 directed edges,
  500 route entries and 499 transitions; zero-step start=goal cases are
  valid. Duplicate IDs, duplicate JSON members, duplicate directed edges,
  non-finite constants, missing or extra observations, mismatched origins,
  incorrect suite hashes, and unsupported schema versions are rejected.

The suite file should be reviewed and frozen before looking at the candidate.
For a different oracle or case set, author a new suite revision and evaluate
both runs on it. This avoids silently changing the test while grading a run.
All labels are inert strings; no tool calls or external data are executed.

## Gate and replay

Each case has baseline/candidate pass status and deterministic failure reasons.
The comparison distinguishes stable pass, newly failing regression, improvement,
and persistent failure. A newly failing case always yields `REGRESSION` even
if the aggregate count is unchanged or improves. `NO_NEW_FAILURES` is not a
claim that all cases passed.

The export writes canonical suite, baseline, candidate, report, standalone
Python verifier and manifest into a new evidence directory; it refuses existing
paths. The manifest hashes the five payload files. A verifier obtained from
a trusted current checkout checks exact file membership, regular-file status,
payload hashes, engine identity and recomputes the report. A self-contained
bundle allows offline reproduction with Python 3.12 and no dependencies;
do not execute an untrusted bundle's code. No signature or external
attestation is provided. Producer metadata, oracle quality, representativeness,
model versions and data custody beyond the specified logs are not proven.

## Reproduction

Run the commands in the README using the three supplied constructed JSON
inputs. The baseline fails `sort-notes`; the candidate fixes it but fails
`find-library`. There is one stable pass, one improvement, one regression,
and zero persistent failures. Both failure totals equal one. This is a
deliberate falsification example for an aggregate-only gate, not a benchmark.

Run the focused regression tests:

```sh
PYTHONPATH=apps/api python -m unittest discover -s tests -p 'test_agent_replay.py' -v
```

The tests exercise the actual command line and portable replay, known
impossible suites, zero-step navigation, duplicate and malformed inputs,
frozen coverage, invalid observed transitions, rehashed false reports and
extra/missing/symlink files. The existing detector-replay tests remain
unchanged.

The optional trace-capture demo runs two small deterministic toy policies
over separate synthetic inputs without passing the acceptance oracle into
those policies. The baseline explores graph edges with breadth-first search
but only sorts two notes; the candidate sorts the full list but emits an
illegal direct waypoint. The generated observations agree exactly with the
static sample and replay to the same intentionally failing gate. This is a
real execution of the toy programs, not a trained-model or real-world result.

```sh
PYTHONPATH=apps/api python examples/agent-trace/run_demo.py --export toy-run-evidence
PYTHONPATH=apps/api python -m failureloop.agent_replay verify toy-run-evidence
```

## Import one observation per JSONL line

For existing logs, normalize each recorded episode into an inert observation,
using the original acceptance semantics rather than substituting a simpler
oracle. Freeze the suite independently before reading the candidate. Each line
must contain exactly `case_id` and `observation`; the complete log must cover
the suite once, with no duplicate, omitted or extra case, and every observation
must match its case kind. For example:

```json
{"case_id":"safe-categorical-example","observation":{"action":"organize","outcome":"complete"}}
```

The importer refuses malformed JSON, duplicate members, non-UTF-8, oversized
files, blank lines, symlinks and existing output paths. It validates the complete
run with the unchanged replay engine, and emits the exact canonical suite hash
and run hash. It does not claim the producer's labels are correct.

```sh
PYTHONPATH=apps/api python -m failureloop.agent_import \
  examples/agent-trace/suite.json examples/agent-trace/baseline.jsonl \
  --run-id baseline-v1 --producer constructed-example --output baseline.json
PYTHONPATH=apps/api python -m failureloop.agent_import \
  examples/agent-trace/suite.json examples/agent-trace/candidate.jsonl \
  --run-id candidate-v2 --producer constructed-example --output candidate.json
PYTHONPATH=apps/api python -m failureloop.agent_replay compare \
  examples/agent-trace/suite.json baseline.json candidate.json --export comparison-evidence
```

When importing a continuous-position simulation outcome (such as arrival within
a defined radius), encode it as an action/outcome case after independently
checking that simulator's acceptance rule. Do not convert cell entry or
recognition into arrival, or invent a discrete graph path. Regression replay
counts per-case outcome changes; it does not replace the simulator's physical
replay or the source study's statistical analysis.
