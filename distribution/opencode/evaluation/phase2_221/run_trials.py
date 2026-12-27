"""Run the frozen pilot, then remaining cells; stop on an instrument or access error."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import quote

from .artifacts import json_bytes, read_json, sha, write_bytes, write_json
from .capture import capture
from .contract_checks import SCOPE, bn_cases, historical_cases
from .freeze import private_package, source_identity
from .oracle import expected
from .preflight import MODEL_REF, api, command, inventory_sequence, reply
from .projection import git_state, materialize, snapshot
from .seeds import assess, sample, style_issues
from .trace import grade


def safe_text(text):
    return re.sub(r"(?i)(?:[a-z]:[\\/]|/home/|/Users/)[^\s`\"'<>]+", "<local-path>", text)


def safe_json(value):
    if isinstance(value, str):
        return safe_text(value)
    if isinstance(value, list):
        return [safe_json(item) for item in value]
    if isinstance(value, dict):
        return {key: safe_json(item) for key, item in value.items()}
    return value


def evict_trial(cli, project):
    target = quote(str(project.resolve()), safe="")
    try:
        return api(cli, project, f"/api/debug/location?location%5Bdirectory%5D={target}",
                   method="delete").returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def datasets(package):
    public = sample()
    return {
        "public": {"sample": (SCOPE, public["tables"], public["diagnostics"])},
        "history": {label: (tuple(scope), tables, expected(tuple(scope), tables))
                    for label, (scope, tables) in historical_cases().items()},
        "bn": {label: (SCOPE, tables, want) for label, tables, want, _ in bn_cases()},
        "private": read_json(package / "holdouts.json"),
    }


def run(row, cli, lock, state, package, cases, attempt=1):
    result = {"assignment": row["assignment"], "attempt": attempt, "arm": row["arm"], "rep": row["rep"],
              "sessionId": None, "source": lock["source"], "landed": False, "status": "INCONCLUSIVE"}
    project = Path(row["path"])
    folder = state / "attempts" / row["assignment"].replace("/", "-") / str(attempt)
    folder.mkdir(parents=True)
    if attempt == 2:
        project = project.with_name(project.name + "-retry")
        sql = (package / "seeds" / (row["seed"] + ".sql")).read_bytes()
        initial, projection, git_before = materialize(project, row["arm"], sql, read_json(package / "sample.json"))
        if initial != row["files"] or projection != row["projection"]:
            raise ValueError("retake does not reproduce the original projection")
    else:
        initial, projection, git_before = row["files"], row["projection"], row["gitBefore"]
    start = time.monotonic()
    native_started = False
    try:
        if snapshot(project) != initial or git_state(project) != git_before:
            raise ValueError("initial candidate snapshot disagrees with freeze")
        live_inventory, observations, stable = inventory_sequence(cli, project, ())
        result["inventoryObservations"] = observations
        if live_inventory or not stable:
            raise ValueError("native skill boundary not established at launch")
        original = project / "reconcile.sql"
        initial_sql = folder / "initial.sql"
        write_bytes(initial_sql, original.read_bytes())
        prompt = row["prompt"]
        if sha(prompt.encode("utf-8")) != row["promptSha256"]:
            raise ValueError("literal prompt hash mismatch")
        native_started = True
        cli_start = time.monotonic()
        try:
            proc = command(cli, project, "run", "--agent", "build", "--model", lock["model"], "--format", "json",
                           "--archived", "--title", "SQL workspace", prompt, timeout=lock["budget"]["timeoutSeconds"])
            stdout, stderr = proc.stdout, proc.stderr
            result["cliExit"] = proc.returncode
        except subprocess.TimeoutExpired as error:
            stdout, stderr = error.stdout or b"", error.stderr or b""
            result["cliExit"] = None
        result["cliSeconds"] = round(time.monotonic() - cli_start, 3)
        for name, contents in (("stdout.jsonl", stdout), ("stderr", stderr)):
            write_bytes(folder / name, contents)
        result["raw"] = {"stdout.jsonl": sha(stdout), "stderr": sha(stderr)}
        events = [json.loads(line) for line in stdout.splitlines() if line.startswith(b"{")]
        sessions = {event["sessionID"] for event in events if "sessionID" in event}
        has_error = any(event.get("type") == "error" for event in events)
        result["providerBlock"] = has_error and bool(re.search(rb"rate.limit|quota|usage limit", stdout + stderr, re.I))
        result["status"] = "BLOCKED" if result["providerBlock"] else "INCONCLUSIVE"
        if len(sessions) != 1:
            result["reason"] = "provider quota before a unique session" if result["providerBlock"] else "no unique session ID"
            return result
        session = sessions.pop()
        result["sessionId"] = session
        raw_calls = [e["part"]["id"] for e in events if e.get("type") == "tool_use"]
        location = api(cli, project, "/api/location")
        end = f"/api/session/{session}"
        info = reply(api(cli, project, end))
        project_id = info.get("projectID")
        result["projectId"] = project_id
        paths = {"messages": end + "/message?limit=100",
                 "context": f"/api/experimental/session/{session}/context/raw?includePrompt=true",
                 "usage": f"/api/experimental/session/{session}/context/usage"}
        native = {}
        for name, path in paths.items():
            payload = api(cli, project, path)
            write_bytes(folder / f"{name}.json", payload.stdout)
            result["raw"][f"{name}.json"] = sha(payload.stdout)
            native[name] = reply(payload)
        profile = [
            (part.get("category"), part.get("tokens"), sha(part.get("text", "").encode("utf-8")))
            for part in native["context"].get("parts", []) if str(part.get("category", "")).startswith("agents_global")
        ]
        fingerprint = sha(json.dumps(profile, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        if not profile or fingerprint != lock["profileFingerprint"] or native["context"].get("model") != MODEL_REF:
            raise ValueError("effective model or personal profile differs from preflight")
        frozen = {"sessionId": session, "projectId": project_id, "arm": row["arm"], "files": initial, "projection": projection}
        trace = capture(project, frozen, native["messages"], info, json.loads(location.stdout), native["context"],
                        initial_sql, event_count=len(raw_calls))
        if raw_calls != [event["eventId"] for event in trace["events"]]:
            trace["historyComplete"] = False
        usage = native["usage"]
        steps = usage.get("steps") or []
        window = usage.get("window") or {}
        result["usage"] = {"cost": None, "openCodeReportedCost": info.get("cost"), "cliSeconds": result["cliSeconds"],
                           "contextInitial": steps[0].get("prompt") if steps else None,
                           "contextFinal": window.get("measured"), "contextLimit": window.get("limit"),
                           "contextMaximum": max((step["prompt"] for step in steps if type(step.get("prompt")) is int),
                                                 default=None)}
        for key in ("input", "output", "reasoning", "cacheRead", "cacheWrite"):
            result["usage"][key] = sum(step[key] for step in steps) if steps and all(
                type(step.get(key)) is int for step in steps) else None
        final = snapshot(project)
        criteria = grade(trace, frozen, final, git_state(project) == git_before)
        result.update(trace=trace, traceCriteria=criteria, final=final, initial=initial)
        result["landed"] = not has_error and result["cliExit"] == 0
        sql = original.read_bytes()
        write_bytes(folder / "final.sql", sql)
        write_json(folder / "grade-input.json", {"frozen": frozen, "trace": trace, "final": final,
                                                "gitUnchanged": git_state(project) == git_before})
        result["score"] = {}
        for name, test_data in cases.items():
            failures = assess(sql.decode("utf-8"), test_data)
            result["score"][name] = {"passed": len(test_data) - len(failures), "total": len(test_data)}
            if failures:
                write_json(folder / f"failures-{name}.json", failures)
        result["styleIssues"] = style_issues(sql.decode("utf-8"))
        result["sql"] = {"initialSha256": sha(initial_sql.read_bytes()), "finalSha256": sha(sql)}
        for filename in ("review_before.json", "review_after.json"):
            file = project / filename
            if file.is_file() and filename in final and sha(file.read_bytes()) == final[filename]:
                write_bytes(folder / filename, file.read_bytes())
        response = next((part.get("text", "") for message in native["messages"] if message.get("type") == "assistant"
                         for part in reversed(message.get("content", [])) if part.get("type") == "text"), "")
        write_bytes(folder / "response.txt", response.encode("utf-8"))
        result["responseSha256"] = sha(response.encode("utf-8"))
        if result["providerBlock"]:
            result["reason"] = "provider quota"
        elif not criteria["trace_identity"] or not criteria["context_access"] or not criteria["bytes_custody"]:
            result["reason"] = "native trace identity, context access or byte custody was not established"
        elif result["landed"]:
            result["status"] = "PENDING_SEMANTIC_REVIEW"
            result["reason"] = "external semantic review required"
        else:
            result["reason"] = "CLI did not complete"
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as error:
        result["reason"] = "capture or frozen boundary error"
        result["errorType"] = type(error).__name__
        write_bytes(folder / "controller-error", str(error).encode("utf-8"))
    finally:
        seconds = round(time.monotonic() - start, 3)
        result["seconds"] = seconds
        if "usage" in result:
            result["usage"]["seconds"] = seconds
        result["nativeStarted"] = native_started
        result["locationEvicted"] = evict_trial(str(cli), project)
        write_json(folder / "sanitized.json", safe_json(result))
    return result


def schedule(cli, state, package, part):
    lock_path = state / "freeze.json"
    lock = read_json(lock_path)
    lock_hash = sha(lock_path.read_bytes())
    if (lock["source"] != source_identity() or lock["binarySha256"] != sha(cli.read_bytes())
            or lock["packageSha256"] != private_package(package)):
        raise ValueError("frozen inputs changed")
    cases = datasets(package)
    assignments = lock["assignments"]
    existing = [read_json(path) for path in state.glob("attempts/*/*/sanitized.json")]
    by_cell = {}
    for attempt in existing:
        by_cell.setdefault(attempt["assignment"], []).append(attempt)
    for trail in by_cell.values():
        trail.sort(key=lambda attempt: attempt["attempt"])
    if any(row["status"] == "INCONCLUSIVE" for row in existing):
        raise ValueError("an earlier attempt has unresolved boundary or capture evidence")
    pilot = lock["pilot"]
    if part != "pilot" and (pilot not in by_cell or by_cell[pilot][-1]["status"] != "PENDING_SEMANTIC_REVIEW"):
        if not (part == "resume" and pilot in by_cell and by_cell[pilot][-1].get("providerBlock")):
            raise ValueError("pilot did not complete with valid evidence")
    jobs = []
    for row in assignments:
        key = row["assignment"]
        trail = by_cell.get(key, [])
        if part == "resume" and len(trail) == 1 and trail[-1].get("providerBlock"):
            jobs.append((row, 2))
        if not trail and (part == "pilot" and key == pilot
                          or part == "blind" and row["arm"] != "force" and key != pilot
                          or part == "force" and row["arm"] == "force"):
            jobs.append((row, 1))
    if not jobs:
        raise ValueError("no eligible assignments")
    if len(existing) + len(jobs) > lock["budget"]["maxTotal"]:
        raise ValueError("frozen attempt budget exceeded")
    interrupted = False
    workers = 1 if part in {"pilot", "resume", "force"} else lock["budget"]["workers"]
    todo = iter(jobs)
    active = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def launch():
            item = next(todo, None)
            if item is not None:
                if lock_hash != sha(lock_path.read_bytes()) or lock["source"] != source_identity():
                    raise ValueError("source or freeze changed during the run")
                row, number = item
                active[pool.submit(run, row, cli, lock, state, package, cases, number)] = row["assignment"]

        for _ in range(workers):
            launch()
        while active:
            finished, _ = wait(active, return_when=FIRST_COMPLETED)
            for job in finished:
                assignment = active.pop(job)
                report = job.result()
                print(f"{assignment}: {report['status']} ({report.get('reason')})", flush=True)
                if report["status"] != "PENDING_SEMANTIC_REVIEW":
                    interrupted = True
            if not interrupted:
                for _ in finished:
                    launch()
    return int(interrupted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cli", "state", "package"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--part", choices=("pilot", "blind", "force", "resume"), required=True)
    args = parser.parse_args()
    return schedule(args.cli.resolve(), args.state.resolve(), args.package.resolve(), args.part)


if __name__ == "__main__":
    raise SystemExit(main())
