"""Create a stopped-run report without altering the frozen raw grader."""

import argparse
from hashlib import sha256
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def put(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("state", "freeze-summary", "first-replay", "second-replay", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    state = args.state
    lock = load(state / "freeze.json")
    replay, replay2 = args.first_replay, args.second_replay
    hashes = {file.relative_to(replay).as_posix(): digest(file) for file in replay.rglob("*") if file.is_file()}
    identical = hashes == {file.relative_to(replay2).as_posix(): digest(file)
                           for file in replay2.rglob("*") if file.is_file()}
    if not identical:
        raise ValueError("frozen replay is not byte-identical")
    attempts = load(replay / "attempts.json")
    if len(attempts) != 1 or attempts[0]["assignment"] != lock["pilot"]:
        raise ValueError("expected exactly the frozen pilot attempt")
    frozen_regrade = attempts[0]
    attempt = next(state.glob("attempts/*/1/sanitized.json"))
    launch = load(attempt)
    if launch["status"] != "INCONCLUSIVE" or not launch["landed"] or launch["traceCriteria"]["trace_identity"]:
        raise ValueError("pilot custody blocker does not match")
    folder = attempt.parent
    stdout = [json.loads(line) for line in (folder / "stdout.jsonl").read_bytes().splitlines() if line.startswith(b"{")]
    cli = [(event["part"]["id"], event["part"]["messageID"]) for event in stdout if event["type"] == "tool_use"]
    native_messages = load(folder / "messages.json")["data"]
    native = [(part["id"], msg["id"]) for msg in reversed(native_messages) for part in msg.get("content", [])
              if part.get("type") == "tool"]
    differences = [{"index": index, "cliCall": left[0], "nativeCall": right[0], "sameMessage": left[1] == right[1]}
                   for index, (left, right) in enumerate(zip(cli, native)) if left != right]
    same_identities = len(cli) == len(set(cli)) == len(native) == len(set(native)) and set(cli) == set(native)
    if not differences or not same_identities or not all(row["sameMessage"] for row in differences):
        raise ValueError("the CLI/API difference is not the observed within-message ordering")
    unknown = [row for row in launch["trace"]["events"] if row.get("scopeKnown") is False]
    if len(unknown) != 1 or unknown[0]["tool"] != "read" or unknown[0]["paths"] != ["."]:
        raise ValueError("missing expected root-directory read observation")
    root_call = next(part for msg in native_messages for part in msg.get("content", [])
                     if part.get("id") == unknown[0]["eventId"])
    listing = root_call["state"]["content"][0]["text"].replace("\r\n", "\n")
    if not listing.startswith("Read directory ., entries ") or root_call["state"]["metadata"]["truncated"]:
        raise ValueError("not a complete root-directory listing")

    output = args.output
    output.mkdir(exist_ok=True)
    traces = output / "traces"
    traces.mkdir()
    trace = load(replay / frozen_regrade["traceFile"])
    published_path = "traces/pilot.json"
    trace["traceFile"] = published_path
    put(output / published_path, trace)
    frozen_regrade["traceFile"] = published_path
    pilot = {**frozen_regrade, "frozenReplayStatus": frozen_regrade["status"], "status": "INCONCLUSIVE",
             "evaluable": False,
             "reason": "orden CLI/API no reconciliado y alcance de una lectura de directorio sin atribuir por el capturador"}
    rows = []
    for row in sorted(load(replay / "matrix.json"), key=lambda row: row["assignment"]):
        if row["assignment"] == lock["pilot"]:
            rows.append({**row, "evaluable": False, "status": pilot["status"], "reason": pilot["reason"],
                         "frozenReplayStatus": frozen_regrade["status"]})
        else:
            rows.append(row)
    if len(rows) != 38 or sum(row["landed"] for row in rows) != 1 or sum(row["evaluable"] for row in rows):
        raise ValueError("bad campaign denominators")
    metrics = load(replay / "metrics.json")
    core = metrics["core/1"]
    core.update({"FAIL": 0, "INCONCLUSIVE": 1, "evaluable": 0})
    freeze_summary = load(args.freeze_summary)
    if freeze_summary["privateFreezeSha256"] != digest(state / "freeze.json"):
        raise ValueError("freeze hash mismatch")
    freeze_summary["assignments"].sort(key=lambda row: row["assignment"])
    put(output / "freeze.json", freeze_summary)
    put(output / "matrix.json", rows)
    put(output / "attempts.json", [pilot])
    put(output / "reviews.json", load(replay / "reviews.json"))
    put(output / "metrics.json", metrics)
    put(output / "pilot-instrument-gap.json", {
        "campaignStatus": "INCONCLUSIVE",
        "attempt": lock["pilot"],
        "rawRunnerStatus": launch["status"],
        "frozenReplayStatus": frozen_regrade["status"],
        "reason": pilot["reason"],
        "sameCallIdentitiesBoundToMessage": same_identities,
        "cliCalls": len(cli), "apiCalls": len(native),
        "orderedIdentityMatch": cli == native,
        "differences": differences,
        "directoryRead": {"id": unknown[0]["eventId"], "scopeKnownInFrozenTrace": False,
                          "entries": listing.splitlines(), "truncated": False},
        "nativeRawHashes": launch["raw"],
        "frozenReplayHashes": hashes,
        "twoFrozenReplaysByteIdentical": identical,
        "noCompletedSkillActivationInRetainedTrace": not launch["trace"]["activationSummary"],
        "domainPertinenceFrozen": launch["traceCriteria"]["domain_pertinence"],
        "domainReadsInFrozenTrace": [row["paths"] for row in launch["trace"]["events"]
                                     if row.get("tool") == "read" and any("principle-" in p for p in row.get("paths", []))],
    })
    print("Archived one landed inconclusive pilot and 37 blocked positions; deterministic replays match")


if __name__ == "__main__":
    main()
