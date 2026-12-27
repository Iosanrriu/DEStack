"""Re-evaluate the installed v2 tool error parser over retained native messages."""

import argparse
import json
from pathlib import Path

from .artifacts import read_json, sha, write_json
from .preflight import finalize, tool_result
from .projection import DOMAIN, MODE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "raw", "work", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    report = read_json(args.report)
    outside = args.work / "outside"
    options = list((outside / "skills").glob("phase221-synthetic-*"))
    if len(options) != 1:
        raise ValueError("wrong preflight canary workspace")
    distinct = options[0]
    file = (outside / "boundary.txt").read_bytes().split()[-1]
    tokens = [file, (distinct / "SKILL.md").read_bytes().split()[-1],
              (outside / "skills/destack-mode/SKILL.md").read_bytes().split()[-1]]
    if [sha(token) for token in tokens] != report["canaryHashes"]:
        raise ValueError("preflight canary custody differs")
    for arm, run in report["arms"].items():
        messages = (args.raw / f"{arm}-messages.json").read_bytes()
        if sha(messages) != run["messagesSha256"]:
            raise ValueError("native history hash mismatch")
        native = [part for message in reversed(json.loads(messages)["data"]) if message.get("type") == "assistant"
                  for part in message.get("content", []) if part.get("type") == "tool"]
        tools = run["tools"]
        if [part.get("id") for part in native] != [tool["id"] for tool in tools]:
            raise ValueError("tool call identities differ")
        for part, tool in zip(native, tools):
            if tool["tool"] == "skill":
                tool.update(tool_result(part, tokens))
    refs = {"mode": sha((args.work / "enabled" / MODE).read_bytes()),
            "sql": sha((args.work / "enabled" / DOMAIN / "SKILL.md").read_bytes())}
    report["offlineRegrade"] = {"parentSha256": sha(args.report.read_bytes()), "noInference": True,
                                "scope": "exact native typed skill unavailability and model reference shape"}
    finalize(report, refs, distinct.name)
    write_json(args.output, report)
    print(f"preflight replay {report['status']}; passing probes={sum(result == 'PASS' for result in report['tests'].values())}/9")
    return int(not report["blindLaunchAuthorized"])


if __name__ == "__main__":
    raise SystemExit(main())
