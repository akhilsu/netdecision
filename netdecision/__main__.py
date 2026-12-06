import argparse
import json
from pathlib import Path
from time import perf_counter

from .benchmark import combine_results, evaluate, read_incidents
from .checkpoint import REVISION, download_checkpoint, load_checkpoint
from .triage import RUNBOOKS, combined_choice, laya_choice, rules_choice

FIXTURES = Path(__file__).resolve().parents[1] / "examples" / "incidents.jsonl"


def triage(args):
    evidence = args.incident.read_text(encoding="utf-8").strip()
    if not evidence:
        raise ValueError("The incident file is empty.")
    choice, scores = laya_choice(load_checkpoint(args.device), evidence)
    baseline = rules_choice(evidence)
    recommendation = combined_choice(choice, baseline)
    if args.json:
        print(json.dumps({
            "laya": choice,
            "rules": baseline,
            "recommendation": recommendation,
            "scores": scores,
            "runbook": RUNBOOKS[recommendation],
        }, indent=2))
        return
    print(f"Laya            {choice}\nRules           {baseline}\nRecommendation  {recommendation}")
    print(f"\n{RUNBOOKS[recommendation]}")
    print("\nRaw model scores  " + "  ".join(f"{name} {score:.3f}" for name, score in scores.items()))


def benchmark(args):
    incidents = read_incidents(args.incidents)
    start = perf_counter()
    agent = load_checkpoint(args.device)
    model_load_ms = (perf_counter() - start) * 1000
    laya_choice(agent, "BGP neighbor status is unavailable.")  # Untimed model warm-up.
    results = {
        "device": str(agent.device),
        "checkpoint_revision": REVISION,
        "model_load_ms": model_load_ms,
        "rules": evaluate(incidents, rules_choice),
        "laya": evaluate(incidents, lambda evidence: laya_choice(agent, evidence)[0]),
    }
    results["combined"] = combine_results(results["rules"], results["laya"])
    if args.json:
        print(json.dumps(results, indent=2))
        return

    print(f"{len(incidents)} cases | {agent.device} | model load {model_load_ms:.0f} ms")
    for name in ("rules", "laya", "combined"):
        row = results[name]
        print(
            f"{name:8}  {row['correct']}/{row['cases']} correct  "
            f"{row['missed_reviews']}/{row['review_cases']} missed reviews  "
            f"{row['unnecessary_reviews']} unnecessary reviews  "
            f"{row['median_ms']:.3f} ms median"
        )
    print("\nIncident                  Expected        Rules           Laya            Combined")
    for rules, laya, combined in zip(
        results["rules"]["results"], results["laya"]["results"], results["combined"]["results"], strict=True,
    ):
        print(
            f"{rules['id']:25} {rules['expected']:15} {rules['predicted']:15} "
            f"{laya['predicted']:15} {combined['predicted']}"
        )


def main():
    parser = argparse.ArgumentParser(description="Triage recorded BGP incidents with local Laya.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="download the pinned checkpoint")

    single = commands.add_parser("triage", help="triage a UTF-8 evidence file")
    single.add_argument("incident", type=Path)

    bench = commands.add_parser("benchmark", help="compare Laya and rules on labeled JSONL")
    bench.add_argument("--incidents", type=Path, default=FIXTURES)
    for command in (single, bench):
        command.add_argument("--device", choices=("cpu", "mps"), default="cpu")
        command.add_argument("--json", action="store_true", help="write machine-readable results")

    args = parser.parse_args()
    try:
        if args.command == "setup":
            print(download_checkpoint())
        elif args.command == "triage":
            triage(args)
        else:
            benchmark(args)
    except ModuleNotFoundError as error:
        parser.exit(1, f"Missing dependency {error.name!r}. Run `python -m pip install -r requirements.txt`.\n")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"NetDecision: {error}\n")


if __name__ == "__main__":
    main()
