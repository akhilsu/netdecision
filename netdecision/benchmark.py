import json
from dataclasses import dataclass
from statistics import median
from time import perf_counter

from .triage import BGP, combined_choice


@dataclass(frozen=True)
class Incident:
    id: str
    evidence: str
    expected: str


def read_incidents(path, workflow=BGP):
    incidents = []
    seen = set()
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                incident = Incident(row["id"], row["evidence"], row["expected"])
                if not all(isinstance(value, str) and value.strip() for value in vars(incident).values()):
                    raise ValueError("id, evidence and expected must be nonempty strings")
                if incident.id in seen:
                    raise ValueError(f"duplicate incident id {incident.id!r}")
                if incident.expected not in workflow.runbooks:
                    raise ValueError(f"unknown runbook {incident.expected!r}")
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f"{path}:{line_number}: {error}") from error
            incidents.append(incident)
            seen.add(incident.id)

    if not incidents:
        raise ValueError(f"{path}: expected at least one incident")
    return incidents


def evaluate(incidents, classify):
    results = []
    for incident in incidents:
        start = perf_counter()
        prediction = classify(incident.evidence)
        elapsed_ms = (perf_counter() - start) * 1000
        results.append({
            "id": incident.id,
            "expected": incident.expected,
            "predicted": prediction,
            "latency_ms": elapsed_ms,
        })

    return summarize(results)


def combine_results(rules, laya):
    return summarize([
        {
            "id": baseline["id"],
            "expected": baseline["expected"],
            "predicted": combined_choice(model["predicted"], baseline["predicted"]),
            "latency_ms": baseline["latency_ms"] + model["latency_ms"],
        }
        for baseline, model in zip(rules["results"], laya["results"], strict=True)
    ])


def summarize(results):
    correct = sum(row["expected"] == row["predicted"] for row in results)
    review_cases = [row for row in results if row["expected"] == "review"]
    return {
        "cases": len(results),
        "correct": correct,
        "accuracy": correct / len(results),
        "review_cases": len(review_cases),
        "missed_reviews": sum(row["predicted"] != "review" for row in review_cases),
        "unnecessary_reviews": sum(
            row["predicted"] == "review" and row["expected"] != "review" for row in results
        ),
        "median_ms": median(row["latency_ms"] for row in results),
        "results": results,
    }
