import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from netdecision.__main__ import FIXTURES
from netdecision.benchmark import Incident, evaluate, read_incidents
from netdecision.checkpoint import MODEL_DIR, MODEL_FILES, EvidenceTooLong, load_checkpoint
from netdecision.triage import DNS, QUESTIONS, RUNBOOKS, WORKFLOWS, analyze_evidence, combined_choice, laya_choice, rules_choice
from netdecision.web import MAX_EVIDENCE


class TriageTests(unittest.TestCase):
    def test_rules_route_literal_signals(self):
        for evidence, expected in (
            ("interface link down", "physical_link"),
            ("BGP Hold Timer Expired", "bgp_session"),
            ("Inbound prefix-list denied the route", "route_policy"),
            ("link down and hold timer expired", "review"),
            ("no device data", "review"),
        ):
            with self.subTest(evidence=evidence):
                self.assertEqual(rules_choice(evidence), expected)

    def test_model_adapter_uses_only_evidence_and_fixed_runbooks(self):
        scores = dict.fromkeys(RUNBOOKS, 0.25)

        def predict(evidence, questions):
            self.assertEqual(evidence, "Customer reported intermittent reachability.")
            self.assertEqual(questions, QUESTIONS)
            return {"answers": {"runbook": {"choice": "review", "probabilities": scores}}}

        self.assertEqual(
            laya_choice(SimpleNamespace(predict=predict), "Customer reported intermittent reachability."),
            ("review", scores),
        )

    def test_model_adapter_rejects_unrecognized_choice(self):
        agent = SimpleNamespace(predict=lambda *_: {
            "answers": {"runbook": {"choice": "new_label", "probabilities": {}}},
        })
        with self.assertRaisesRegex(ValueError, "unexpected"):
            laya_choice(agent, "BGP neighbor unreachable.")

    def test_combined_choice_requires_agreement(self):
        self.assertEqual(combined_choice("bgp_session", "bgp_session"), "bgp_session")
        self.assertEqual(combined_choice("bgp_session", "physical_link"), "review")
        self.assertEqual(combined_choice("route_policy", "review"), "review")

    def test_dns_uses_its_own_model_choices_and_rules(self):
        evidence = "The recursive resolver timed out."
        scores = dict.fromkeys(DNS.runbooks, 0.25)

        def predict(state, questions):
            self.assertEqual(state, evidence)
            self.assertEqual(questions, DNS.questions)
            return {"answers": {"runbook": {"choice": "dns_resolver", "probabilities": scores}}}

        result = analyze_evidence(SimpleNamespace(predict=predict), evidence, DNS)
        self.assertEqual(result["recommendation"], "dns_resolver")
        self.assertEqual(result["runbook"], DNS.runbooks["dns_resolver"])
        self.assertEqual(rules_choice(evidence), "review")


class BenchmarkTests(unittest.TestCase):
    def test_fixtures_cover_all_runbooks(self):
        incidents = read_incidents(FIXTURES)
        self.assertEqual({incident.expected for incident in incidents}, RUNBOOKS.keys())

    def test_dns_fixtures_cover_all_dns_runbooks(self):
        incidents = read_incidents(DNS.fixture_path, DNS)
        self.assertEqual({incident.expected for incident in incidents}, DNS.runbooks.keys())
        with self.assertRaisesRegex(ValueError, "unknown runbook"):
            read_incidents(DNS.fixture_path)

    def test_rejects_duplicate_ids(self):
        row = json.dumps({"id": "case-1", "evidence": "No data", "expected": "review"})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "incidents.jsonl"
            path.write_text(f"{row}\n{row}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "incidents.jsonl:2: duplicate"):
                read_incidents(path)

    def test_metrics_distinguish_missed_and_unnecessary_reviews(self):
        incidents = [
            Incident("a", "hold timer expired", "bgp_session"),
            Incident("b", "obs unavailable", "route_policy"),
            Incident("c", "link down", "review"),
        ]
        result = evaluate(incidents, rules_choice)
        self.assertEqual(result["correct"], 1)
        self.assertEqual(result["missed_reviews"], 1)
        self.assertEqual(result["unnecessary_reviews"], 1)
        self.assertGreaterEqual(result["median_ms"], 0)


@unittest.skipUnless(all((MODEL_DIR / name).is_file() for name in MODEL_FILES), "local checkpoint required")
class CheckpointTests(unittest.TestCase):
    def test_rejects_dense_evidence_within_browser_character_limit(self):
        evidence = ("f9:" * 350) + "\nThe recursive resolver timed out."
        self.assertLess(len(evidence), MAX_EVIDENCE)
        with load_checkpoint("cpu") as agent:
            for workflow in WORKFLOWS.values():
                with self.subTest(workflow=workflow.name), self.assertRaisesRegex(EvidenceTooLong, "token limit"):
                    laya_choice(agent, evidence, workflow)
