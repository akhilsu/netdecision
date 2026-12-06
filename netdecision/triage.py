import re
from dataclasses import dataclass
from pathlib import Path

RUNBOOKS = {
    "physical_link": "Check interface state, carrier changes, optics, and error counters.",
    "bgp_session": "Check neighbor state, recent BGP notifications, and session timers.",
    "route_policy": "Compare received and accepted prefixes against the intended route policy.",
    "review": "Ask an engineer to reconcile the evidence or collect a fresh snapshot.",
}

QUESTIONS = {
    "runbook": {
        "type": "choice",
        "instructions": "Pick the first diagnostic runbook supported by these network observations.",
        "criteria": {
            "physical_link": "Loss of carrier, failed optics, or physical interface errors.",
            "bgp_session": "Peer stopped exchanging BGP messages while the link remains up.",
            "route_policy": "Session remains established but a policy filters expected routes.",
            "review": "Evidence is missing, contradictory or too weak to select a runbook.",
        },
    }
}

# Baseline uses literal signals from the same evidence supplied to Laya.
SIGNALS = {
    "physical_link": re.compile(r"link (?:down|flap)|loss of signal|crc errors (?:rose|increased)|no carrier", re.I),
    "bgp_session": re.compile(r"hold timer expired|peer reset|notification received|keepalives stopped", re.I),
    "route_policy": re.compile(r"prefix-list den(?:y|ied)|route-map den(?:y|ied)|policy reject|filtered by", re.I),
}


@dataclass(frozen=True)
class Workflow:
    name: str
    hint: str
    placeholder: str
    fixtures: str
    samples: dict[str, str]
    titles: dict[str, str]
    runbooks: dict[str, str]
    questions: dict
    signals: dict[str, re.Pattern]

    @property
    def fixture_path(self):
        return Path(__file__).resolve().parents[1] / "examples" / self.fixtures


BGP = Workflow(
    name="BGP routing",
    hint="Use recent observations for one peer or affected route.",
    placeholder="Include neighbor state, interface status, and any changes in reachability.",
    fixtures="incidents.jsonl",
    samples={
        "timer-expiry": "BGP session",
        "optic-los": "Physical link",
        "import-prefix-list": "Route policy",
        "partial-telemetry": "Incomplete evidence",
    },
    titles={
        "physical_link": "Check the physical link",
        "bgp_session": "Check the BGP session",
        "route_policy": "Check route policy",
        "review": "Request engineer review",
    },
    runbooks=RUNBOOKS,
    questions=QUESTIONS,
    signals=SIGNALS,
)

DNS = Workflow(
    name="DNS resolution",
    hint="Include the queried name and what changed between clients or resolvers.",
    placeholder="Include which client and resolver were used, the response code, and any comparison queries.",
    fixtures="dns-incidents.jsonl",
    samples={
        "client-configuration": "Client settings",
        "resolver-timeout": "Resolver timeout",
        "missing-record": "Missing record",
        "missing-query-data": "Incomplete evidence",
    },
    titles={
        "dns_client": "Check the client DNS settings",
        "dns_resolver": "Check the recursive resolver",
        "dns_authority": "Check the authoritative DNS zone",
        "review": "Request engineer review",
    },
    runbooks={
        "dns_client": "Compare the affected client's resolver settings, search domains, and local cache with a working client.",
        "dns_resolver": "Check whether the configured recursive resolver responds. Compare results with another resolver and review the resolver's recent health.",
        "dns_authority": "Check the authoritative answer, the zone record, and delegation for the queried name.",
        "review": RUNBOOKS["review"],
    },
    questions={
        "runbook": {
            "type": "choice",
            "instructions": "Choose the first troubleshooting step supported by evidence from a failed DNS lookup.",
            "criteria": {
                "dns_client": "Client-specific DNS settings or cache issue, while other clients get the correct answer.",
                "dns_resolver": "The recursive resolver is timing out or failing, while another resolver or the authoritative server works.",
                "dns_authority": "The authoritative DNS server confirms a missing record, wrong record, or delegation issue.",
                "review": "Observations are missing, conflicting, or too weak to choose a DNS component.",
            },
        },
    },
    signals={
        "dns_client": re.compile(r"wrong dns server|stale client cache|incorrect search suffix|incorrect client resolver", re.I),
        "dns_resolver": re.compile(r"recursive resolver time[ds]? out|resolver returns servfail|recursive resolver unreachable", re.I),
        "dns_authority": re.compile(r"authoritative (?:server )?returns nxdomain|authoritative record is missing|broken delegation|incorrect authoritative record", re.I),
    },
)

WORKFLOWS = {"bgp": BGP, "dns": DNS}


def rules_choice(evidence, workflow=BGP):
    matches = [label for label, pattern in workflow.signals.items() if pattern.search(evidence)]
    return matches[0] if len(matches) == 1 else "review"


def combined_choice(model, baseline):
    return model if model == baseline else "review"


def laya_choice(agent, evidence, workflow=BGP):
    answer = agent.predict(evidence, workflow.questions)["answers"]["runbook"]
    choice = answer["choice"]
    probabilities = answer["probabilities"]
    if choice not in workflow.runbooks or probabilities.keys() != workflow.runbooks.keys():
        raise ValueError("Laya returned an unexpected set of runbook options.")
    return choice, probabilities


def analyze_evidence(agent, evidence, workflow=BGP):
    choice, scores = laya_choice(agent, evidence, workflow)
    baseline = rules_choice(evidence, workflow)
    recommendation = combined_choice(choice, baseline)
    return {
        "laya": choice,
        "rules": baseline,
        "recommendation": recommendation,
        "scores": scores,
        "runbook": workflow.runbooks[recommendation],
    }
