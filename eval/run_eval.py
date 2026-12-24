#!/usr/bin/env python3
"""Run eval/questions.json against a running backend. Each question is a paid API call.

Usage: python3 eval/run_eval.py [http://127.0.0.1:8001]
"""

import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"


def problems(case: dict) -> list[str]:
    request = urllib.request.Request(
        f"{BASE}/api/ask",
        data=json.dumps({"question": case["question"]}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            body = json.load(response)
    except OSError as exc:
        return [f"request failed: {exc}"]

    found = []
    if body["found"] != case["should_answer"]:
        found.append(f"found={body['found']}, expected {case['should_answer']}")
    if bool(body["citations"]) != case["should_answer"]:
        found.append(f"{len(body['citations'])} citations")
    for text in case.get("must_include", []):
        if text.lower() not in body["answer"].lower():
            found.append(f"answer lacks {text!r}")
    file, page = case.get("expected_file"), case.get("expected_page")
    if file and not any(
        c["file"] == file and page in (None, c.get("page")) for c in body["citations"]
    ):
        found.append(f"no citation to {file}" + (f" page {page}" if page else ""))
    if found:
        found.append(f"answer was: {body['answer'][:200]}")
    return found


def main() -> int:
    cases = json.loads(Path(__file__).with_name("questions.json").read_text())
    ready = [case for case in cases if not case["question"].startswith("Replace with")]
    for case in cases:
        if case not in ready:
            print(f"SKIP {case['id']}: still the placeholder question")

    failed = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for case, found in zip(ready, pool.map(problems, ready)):
            print(f"{'FAIL' if found else 'PASS'} {case['id']}: {case['question']}")
            for problem in found:
                print(f"     {problem}")
            failed += bool(found)
    print(f"{len(ready) - failed} passed, {failed} failed, {len(cases) - len(ready)} skipped")
    return 1 if failed or not ready else 0


if __name__ == "__main__":
    sys.exit(main())
