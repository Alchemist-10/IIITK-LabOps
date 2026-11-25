"""Compare actual live routing results without claiming an unmeasured saving."""
import argparse
import json
from pathlib import Path


def compare(single, dynamic):
    if single["mode"] not in {"gemini", "groq"} or dynamic["mode"] != single["mode"]:
        raise ValueError("Routing comparisons require live reports from the same provider, not offline timings")
    if {c["id"] for c in single["cases"]} != {c["id"] for c in dynamic["cases"]}:
        raise ValueError("Reports must cover the same scenarios")
    first, second = single["estimated_model_cost_usd"], dynamic["estimated_model_cost_usd"]
    return {"scenarios": single["scenarios"], "single_pass_rate": single["pass_rate"], "dynamic_pass_rate": dynamic["pass_rate"],
        "quality_delta": dynamic["pass_rate"]-single["pass_rate"],
        "single_p95_ms": single["p95_request_latency_ms"], "dynamic_p95_ms": dynamic["p95_request_latency_ms"],
        "estimated_cost_saving_fraction": (first-second)/first if first and second is not None else None,
        "note": "Interpret savings only alongside quality. Missing prices stay unknown. Live judge overhead and infrastructure are separate."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("single")
    parser.add_argument("dynamic")
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(Path(args.single).read_text()), json.loads(Path(args.dynamic).read_text())), indent=2))
