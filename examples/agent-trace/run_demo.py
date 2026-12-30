"""Run two tiny deterministic, intentionally different policies against toy inputs.

No model, external tool, personal data or network. The oracle is not passed to
either policy. This demonstrates trace capture, not real-world agent ability.
"""
import argparse
from collections import deque
import json
from pathlib import Path

from failureloop.agent_replay import canonical, digest, export, read_json


def breadth_first_route(graph, start, goal):
    queue = deque([[start]])
    seen = {start}
    while queue:
        route = queue.popleft()
        if route[-1] == goal:
            return route
        for neighbor in graph[route[-1]]:
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(route + [neighbor])
    return []


def execute_policy(inputs, candidate):
    # These policies read only the independent toy task inputs, not the suite.
    request = inputs["request"]
    if candidate and request["closing_time"] is None:
        choice = "ask-closing-time"
    elif request["day"] is None:
        choice = "ask-day"
    else:
        choice = "answer"

    notes = inputs["notes"]
    # Baseline bug: sorts only first two notes, leaving the third unsorted.
    organized = sorted(notes) if candidate else sorted(notes[:2]) + notes[2:]
    outcome = "complete" if organized == sorted(notes) else "pending"

    world = inputs["navigation"]
    # Candidate bug: emits a direct waypoint without following the graph.
    route = ([world["start"], world["goal"]] if candidate else
             breadth_first_route(world["graph"], world["start"], world["goal"]))
    return {
        "clarify-request": {"choice": choice},
        "sort-notes": {"action": "sort-by-title", "outcome": outcome},
        "find-library": {"route": route},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", required=True, metavar="NEW_DIRECTORY")
    args = parser.parse_args()
    directory = Path(__file__).resolve().parent
    suite = read_json(directory / "suite.json")
    inputs = read_json(directory / "toy-inputs.json")
    runs = []
    for candidate in (False, True):
        slot = "candidate-v2" if candidate else "baseline-v1"
        runs.append({"schema_version": 1, "suite_hash": digest(canonical(suite)),
                     "run_id": slot, "producer": "toy-policy-demo-v1",
                     "origin": "constructed", "observations": execute_policy(inputs, candidate)})
    result = export(args.export, suite, *runs)
    print(json.dumps(result, indent=2))
    return 1 if result["verdict"] == "REGRESSION" else 0


if __name__ == "__main__":
    raise SystemExit(main())
