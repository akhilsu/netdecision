import re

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


def rules_choice(evidence):
    matches = [label for label, pattern in SIGNALS.items() if pattern.search(evidence)]
    return matches[0] if len(matches) == 1 else "review"


def combined_choice(model, baseline):
    return model if model == baseline else "review"


def laya_choice(agent, evidence):
    answer = agent.predict(evidence, QUESTIONS)["answers"]["runbook"]
    choice = answer["choice"]
    probabilities = answer["probabilities"]
    if choice not in RUNBOOKS or probabilities.keys() != RUNBOOKS.keys():
        raise ValueError("Laya returned an unexpected set of runbook options.")
    return choice, probabilities


def analyze_evidence(agent, evidence):
    choice, scores = laya_choice(agent, evidence)
    baseline = rules_choice(evidence)
    recommendation = combined_choice(choice, baseline)
    return {
        "laya": choice,
        "rules": baseline,
        "recommendation": recommendation,
        "scores": scores,
        "runbook": RUNBOOKS[recommendation],
    }
