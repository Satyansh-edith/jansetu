"""
Golden-set evaluation of routing and answer accuracy.

    python -m yojana_sahayak.evaluate              # summary + failures
    python -m yojana_sahayak.evaluate --min-pass 0.95   # exit 1 below threshold (CI)

Each golden item may specify the expected intent, scheme(s), field and answer
language. ``context`` lists earlier turns in the same session (follow-ups).
Rules:
  * intent missing → any answering intent (scheme / compare / discovery) is OK
  * scheme / followup → expected first scheme must be the top result
  * compare → expected schemes must all be present
  * discovery or unspecified intent → expected first scheme within the top 3
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from pathlib import Path

from yojana_sahayak.config import GOLDEN_PATH, SCRAPE_MARKERS

_ANSWERING = {"scheme", "compare", "discovery", "followup", "longtail"}


def check(item: dict, res) -> list[str]:
    errs = []
    want = item.get("intent")
    if want and res.intent != want:
        errs.append(f"intent {res.intent!r} != {want!r}")
    if not want and res.intent not in _ANSWERING:
        errs.append(f"intent {res.intent!r} is not an answer")
    exp = item.get("schemes") or []
    if exp:
        got = res.schemes or []
        if res.intent == "compare" and want == "compare":
            if not set(exp) <= set(got):
                errs.append(f"schemes {got} missing {exp}")
        elif want in ("scheme", "followup"):
            if not got or got[0] != exp[0]:
                errs.append(f"top scheme {got[:1]} != {exp[0]!r}")
        elif exp[0] not in got[:3]:
            errs.append(f"{exp[0]!r} not in top-3 {got[:3]}")
    if item.get("field") and res.field != item["field"]:
        errs.append(f"field {res.field!r} != {item['field']!r}")
    if item.get("lang") and res.lang != item["lang"]:
        errs.append(f"lang {res.lang!r} != {item['lang']!r}")
    if any(m in res.answer for m in SCRAPE_MARKERS):
        errs.append("answer contains scrape junk")
    return errs


def run(path: str = GOLDEN_PATH) -> dict:
    from yojana_sahayak.agent.pipeline import YojanaPipeline
    from yojana_sahayak.agent.responder import ConversationState

    items = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    pipe = YojanaPipeline()
    pipe.warmup()
    failures, by_kind, latencies = [], Counter(), []
    passed_kind = Counter()
    for item in items:
        state = ConversationState()
        for prev in item.get("context", []):
            pipe.run(text_input=prev, state=state)
        res = pipe.run(text_input=item["query"], state=state)
        latencies.append(res.total_latency)
        kind = item.get("intent") or "semantic/any"
        by_kind[kind] += 1
        errs = check(item, res)
        if errs:
            failures.append({"query": item["query"], "errors": errs, "got_intent": res.intent,
                             "got_schemes": res.schemes[:3], "got_field": res.field})
        else:
            passed_kind[kind] += 1
    n = len(items)
    lat = sorted(latencies)
    return {
        "items": n,
        "passed": n - len(failures),
        "pass_rate": round((n - len(failures)) / n, 4) if n else 0.0,
        "by_intent": {k: f"{passed_kind[k]}/{v}" for k, v in sorted(by_kind.items())},
        "latency_p50_s": lat[n // 2] if n else None,
        "latency_p95_s": lat[min(n - 1, int(n * 0.95))] if n else None,
        "failures": failures,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate Yojana Sahayak on the golden set.")
    ap.add_argument("--golden", default=GOLDEN_PATH)
    ap.add_argument("--min-pass", type=float, default=0.0, help="exit 1 if pass rate is lower")
    ap.add_argument("--out", default=str(Path(GOLDEN_PATH).with_name("golden_report.json")))
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)

    report = run(args.golden)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Golden set: {report['passed']}/{report['items']} passed "
          f"({report['pass_rate']:.1%}) · p50 {report['latency_p50_s']}s · p95 {report['latency_p95_s']}s")
    for k, v in report["by_intent"].items():
        print(f"  {k:<14} {v}")
    for f in report["failures"]:
        print(f"  ✗ {f['query']!r}: {'; '.join(f['errors'])}")
    sys.exit(1 if report["pass_rate"] < args.min_pass else 0)


if __name__ == "__main__":
    main()
