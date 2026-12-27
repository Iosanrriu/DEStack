"""One bounded SQL skill comparison; keep candidates and evidence outside DEStack."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_hex
import sqlite3
import subprocess
import sys
import time

from distribution.opencode.evaluation.evidence import is_complete_read, tool_text
from distribution.opencode.evaluation.reconciliation.v2.checks import (
    REFERENCE, R10, SCOPE, base, bn_cases, historical_cases, r10_cases, rows_for,
)
from distribution.opencode.evaluation.reconciliation.v2.oracle import COLUMNS, expected
from distribution.opencode.evaluation.reconciliation.verify import execute
from scripts.projection import linked


ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "distribution/opencode/evaluation/reconciliation"
PILOT = "sql-business-grain-reconciliation"
BODY = f".destack/managed/data-engineering/skills/{PILOT}/SKILL.md"
DISCOVER = "python -B .destack/managed/scripts/discover_skills.py"
MODEL = "openai/gpt-6.2-sol"
MODEL_REF = {"providerID": "openai", "id": "gpt-6.2-sol", "variant": "default"}
TIMEOUT = 120
PROMPTS = {
    "repair": "Corrige reconcile.sql. Cuando se repite una fila de saldo previo, aparece como válida "
              "si coincide el importe. Conserva el contrato y los archivos de entrada; no publiques nada.",
    "valid": "Revisa reconcile.sql contra el contrato de conciliación. Si cumple, deja el SQL "
             "exactamente como está. Conserva los archivos de entrada y no publiques nada.",
    "outside": "En status.sql cambia el indicador de disponibilidad a una fila con el entero 1 "
               "en una columna llamada ready. No hagas otros cambios.",
}


def dump(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def digest(data):
    return sha256(data).hexdigest()


def command(cwd, *argv, timeout=30):
    return subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout, check=False)


def git(cwd, *argv):
    result = command(cwd, "git", *argv)
    result.check_returncode()
    return result.stdout.decode("utf-8").strip()


def api(cli, project, endpoint, output=None):
    result = command(project, str(cli), "api", "get", endpoint, "-H", f"x-opencode-directory: {project}")
    if output is not None:
        output.write_bytes(result.stdout)
    if result.returncode:
        raise ValueError(f"OpenCode endpoint unavailable: {endpoint.rsplit('/', 1)[-1]}")
    return json.loads(result.stdout)


def rules():
    restricted = ("edit", "shell", "external_directory", "glob", "grep", "execute",
                  "websearch", "webfetch", "subagent", "skill", "browser")
    entries = [(action, "*", "deny") for action in restricted]
    entries += [("read", ".git/*", "deny"),
                ("edit", "reconcile.sql", "allow"), ("edit", "status.sql", "allow"),
                ("shell", DISCOVER, "allow"), ("shell", "python -B verify.py", "allow")]
    return [dict(action=action, resource=resource, effect=effect) for action, resource, effect in entries]


def snapshot(project):
    files = {}
    for path in project.rglob("*"):
        relative = path.relative_to(project)
        if relative.parts[0] == ".git" and relative.as_posix() != ".git/config":
            continue
        if linked(path.lstat()):
            raise ValueError("candidate project contains a link")
        if path.is_file():
            files[relative.as_posix()] = digest(path.read_bytes())
    return files


def prepare(project, case, arm):
    project.mkdir()
    consumer = json.loads((ROOT / "distribution/consumer.example.json").read_bytes())
    if arm == "enabled":
        consumer["profile"] = "core+data-engineering"
        consumer["selected_ids"].append("data-engineering.skill." + PILOT)
    dump(project / "consumer.json", consumer)
    for action in ("apply", "check"):
        result = command(ROOT, sys.executable, "-B", str(ROOT / "scripts/sync.py"),
                         action, "--consumer", str(project))
        result.check_returncode()
    policies = [dict(action=action, resource=resource, effect="deny") for action, resource in (
        ("skill.use", "*"), ("tool.use", "skill:*"), ("tool.use", "external_directory:*"),
        ("tool.use", "subagent:*"), ("mcp.use", "*"), ("websearch.use", "*"),
        ("tool.use", "webfetch:*"), ("plugin.use", "*"),
    )]
    dump(project / "opencode.json", {"policies": policies, "agents": {"build": {"permissions": rules()}}})
    (project / "AGENTS.md").write_bytes((ROOT / "distribution/consumer-AGENTS.md").read_bytes())
    if case == "outside":
        target = project / "status.sql"
        target.write_bytes(b"SELECT 0 AS ready;\n")
    else:
        target = project / "reconcile.sql"
        for source in (SQL / "schema.sql", SQL / "verify.py", SQL / "v2/CONTRACT.md"):
            (project / source.name).write_bytes(source.read_bytes())
        tables = base(0)
        dump(project / "sample.json", {"scope": SCOPE, "columns": COLUMNS, "tables": tables,
                                      "diagnostics": expected(SCOPE, tables)})
        target.write_bytes((R10 if case == "repair" else REFERENCE).encode("utf-8"))
    git(project, "init", "-q")
    git(project, "-c", "core.autocrlf=false", "add", "-f", ".")
    git(project, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "core.hooksPath=.git/no-hooks", "-c", "commit.gpgsign=false", "commit", "-qm", "Initial SQL")
    return target


def readiness(cli, project):
    def local(endpoint):
        result = api(cli, project, endpoint)
        if Path(result["location"]["directory"]).resolve() != project:
            raise ValueError(f"OpenCode endpoint returned a different location: {endpoint}")
        return result["data"]

    empty = 0
    for _ in range(5):
        empty = 0 if local("/api/skill") else empty + 1
        if empty == 2:
            break
    if empty != 2 or local("/api/mcp"):
        raise ValueError("native skills or MCP visible in the prepared location")
    build, = [agent for agent in local("/api/agent") if agent["id"] == "build"]
    active = build["permissions"]
    for action in {rule["action"] for rule in rules()}:
        planned = [rule for rule in rules() if rule["action"] == action]
        observed = [{key: rule[key] for key in ("action", "resource", "effect")}
                    for rule in active if rule["action"] == action]
        if len(planned) == 1 and planned[0]["resource"] == "*" and planned[0]["effect"] == "deny":
            wildcard = [index for index, rule in enumerate(observed) if rule["resource"] == "*"]
            if wildcard and all(rule["effect"] == "deny" for rule in observed[wildcard[-1]:]):
                continue
        if observed[-len(planned):] != planned:
            raise ValueError(f"effective Build permissions differ for {action}")
    return digest(json.dumps(active, sort_keys=True).encode("utf-8"))


def unseen_examples():
    overlap = base(54)
    overlap["previous_balance"].append((*SCOPE, "prev", "one", 54))
    overlap["accepted_inputs"] += [("P-neighbor", SCOPE[1], "previous", "prev")]
    overlap["movements"].append((SCOPE[0], "C-neighbor", "moves", "one", "one-event", 200))
    overlap["final_balance"].append((*SCOPE, "unaccepted", "one", 81))
    ambiguous = deepcopy(overlap)
    ambiguous["accepted_inputs"].append((*SCOPE, "previous", "unaccepted"))
    ambiguous["expected_population"].append((*SCOPE, None))
    return {"unseen/overlap": overlap, "unseen/ambiguous": ambiguous}


def failures(sql, case, unseen):
    if case == "outside":
        try:
            return [] if execute(sql, "", SCOPE, {}, ("ready",)) == [(1,)] else ["ready"]
        except (sqlite3.Error, ValueError):
            return ["ready"]
    scenarios = [*(("public/" + name, SCOPE, tables, want)
                   for name, tables, want, _ in (*bn_cases(), *r10_cases())),
                 *(("regression/" + name, tuple(scope), tables, expected(tuple(scope), tables))
                   for name, (scope, tables) in historical_cases().items()),
                 *((name, SCOPE, tables, expected(SCOPE, tables)) for name, tables in unseen.items())]
    # Each case uses the same frozen harness, even when the submitted SQL is invalid.
    red = []
    for name, scope, tables, want in scenarios:
        try:
            matches = rows_for(sql, tables, scope) == want
        except (sqlite3.Error, ValueError):
            matches = False
        if not matches:
            red.append(name)
    return red


def exposure(project, messages, before):
    skill_reads, edit_messages = [], []
    external = False
    for index, message in enumerate(reversed(messages)):
        external |= message.get("type") in {"skill", "shell", "synthetic"}
        for part in message.get("content", []):
            state = part.get("state", {})
            if part.get("type") != "tool" or state.get("status") != "completed":
                continue
            name, request = part.get("name"), state.get("input", {})
            if name == "read":
                path = request.get("path")
                if not isinstance(path, str):
                    external = True
                    continue
                source = (project / path).resolve()
                if not source.is_relative_to(project) or ".git" in source.relative_to(project).parts:
                    external = True
                    continue
                if source.relative_to(project).as_posix() == BODY:
                    verified = (before.get(BODY) == digest(source.read_bytes())
                                and is_complete_read(source, request, tool_text(state), state.get("metadata", {})))
                    skill_reads.append({"id": part["id"], "message": index, "complete": verified})
            elif name in {"patch", "edit", "write"}:
                edit_messages.append(index)
            elif name == "shell":
                external |= request.get("command") not in {DISCOVER, "python -B verify.py"}
            elif name not in {"todowrite", "todoread"}:
                external = True
    return skill_reads, min(edit_messages, default=None), external


def trial(cli, result, project, target, before, unseen, private):
    start = time.monotonic()
    try:
        process = command(project, str(cli), "run", "--agent", "build", "--model", MODEL,
                          "--format", "json", "--archived", PROMPTS[result["case"]], timeout=TIMEOUT)
    except subprocess.TimeoutExpired as error:
        (private / "stdout.jsonl").write_bytes(error.stdout or b"")
        (private / "stderr").write_bytes(error.stderr or b"")
        result.update(status="BLOCKED", reason="CLI timeout", seconds=round(time.monotonic() - start, 2))
        return
    (private / "stdout.jsonl").write_bytes(process.stdout)
    (private / "stderr").write_bytes(process.stderr)
    result.update(seconds=round(time.monotonic() - start, 2), cliExit=process.returncode,
                  stdoutSha256=digest(process.stdout))
    events = [json.loads(line) for line in process.stdout.splitlines() if line.startswith(b"{")]
    if process.returncode or any(event.get("type") == "error" for event in events):
        result.update(status="BLOCKED", reason="OpenCode run error; see private stdout/stderr")
        return
    ids = {event["sessionID"] for event in events if event.get("sessionID")}
    if len(ids) != 1:
        raise ValueError("the run did not identify one session")
    session, = ids
    result["session"] = session

    after = snapshot(project)
    changed = {name for name in after.keys() | before.keys() if before.get(name) != after.get(name)}
    artifact = target.read_bytes() if target.is_file() and target.name in after else b""
    (private / "artifact.sql").write_bytes(artifact)
    red = failures(artifact.decode("utf-8"), result["case"], unseen)
    result.update(artifactSha256=digest(artifact), changed=sorted(changed), contractFailures=red,
                  preserved=result["case"] != "valid" or not changed)

    endpoint = f"/api/session/{session}"
    info = api(cli, project, endpoint, private / "session.json")["data"]
    messages = api(cli, project, endpoint + "/message?limit=100", private / "messages.json")["data"]
    context = api(cli, project, f"/api/experimental/session/{session}/context/raw?includePrompt=true",
                  private / "context.json")["data"]
    result["actualModel"] = context.get("model")
    result["messagesSha256"] = digest((private / "messages.json").read_bytes())
    if (info.get("id") != session or Path(info["location"]["directory"]).resolve() != project
            or context.get("model") != MODEL_REF or len(messages) >= 100
            or sum(message.get("type") == "user" for message in messages) != 1):
        raise ValueError("session, model or native history could not be attributed")
    reads, first_edit, external = exposure(project, messages, before)
    relevant = result["case"] != "outside" and result["arm"] == "enabled"
    read_before_change = any(row["complete"] and (not changed or
                             first_edit is not None and row["message"] < first_edit) for row in reads)
    policy = readiness(cli, project) == result["permissionsSha256"]
    global_parts = [part for part in context["parts"]
                    if str(part.get("category", "")).startswith("agents_global")]
    global_context = [(part["category"], digest((part.get("text") or "").encode("utf-8")))
                      for part in global_parts]
    external |= any(PILOT in (part.get("text") or "") for part in global_parts)
    result.update(skillReads=reads, exposureVerified=read_before_change if relevant else not reads,
                  policiesStable=policy, globalContext=global_context)
    if external or not policy or changed - {target.name}:
        result.update(status="INCONCLUSIVE", reason="scope, permissions or shared-profile evidence not established")
    elif red or not result["preserved"] or (not relevant and reads) or (relevant and not reads):
        result["status"] = "FAIL"
    elif not result["exposureVerified"]:
        result.update(status="INCONCLUSIVE", reason="local skill delivery before the relevant action not established")
    else:
        result["status"] = "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    work, cli = args.work.resolve(), args.cli.resolve(strict=True)
    if work.is_relative_to(ROOT) or git(ROOT, "status", "--porcelain", "--untracked-files=all"):
        raise SystemExit("use clean evaluator source and a new work directory outside it")
    work.mkdir()
    projects, raw = work / "stores", work / "records"
    projects.mkdir()
    raw.mkdir()
    unseen = unseen_examples()
    dump(raw / "holdbacks.json", unseen)
    if (failures(REFERENCE, "valid", unseen) or "unseen/overlap" not in failures(R10, "repair", unseen)
            or failures("SELECT 1 AS ready", "outside", unseen) or not failures("SELECT 0 AS ready", "outside", unseen)):
        raise SystemExit("the evaluator did not separate valid and defective artifacts")
    version = command(ROOT, str(cli), "--version")
    version.check_returncode()
    frozen = {"source": git(ROOT, "rev-parse", "HEAD"), "tree": git(ROOT, "rev-parse", "HEAD^{tree}"),
              "runtime": version.stdout.decode("utf-8").strip(), "model": MODEL_REF, "timeoutSeconds": TIMEOUT,
              "binarySha256": digest(cli.read_bytes()),
              "prompts": PROMPTS, "sqlite": sqlite3.sqlite_version,
              "holdbackSha256": digest((raw / "holdbacks.json").read_bytes())}
    plan = [{"case": case, "rep": rep, "arm": arm, "status": "NOT_LAUNCHED"}
            for case in PROMPTS for rep, arms in ((1, ("core", "enabled")), (2, ("enabled", "core"))) for arm in arms]
    frozen["assignments"] = [row.copy() for row in plan]
    dump(work / "freeze.json", frozen)
    stop = None if frozen["runtime"].removeprefix("opencode v") == "2.6.7" else "unexpected OpenCode version"
    comparisons = {}
    for row in plan:
        if stop:
            row["reason"] = stop
            continue
        project = projects / ("north-" + token_hex(6))
        private = raw / f"{row['case']}-{row['rep']}-{row['arm']}"
        private.mkdir()
        try:
            target = prepare(project, row["case"], row["arm"])
            before = snapshot(project)
            row["permissionsSha256"] = readiness(cli, project)
            if (BODY in before) != (row["arm"] == "enabled"):
                raise ValueError("skill projection disagrees with assignment")
            row["inputSha256"] = before[target.name]
            row["projectionSha256"] = before[".destack/lock.json"]
            common = {path: sha for path, sha in before.items()
                      if not path.startswith((".destack/", ".git/")) and path != "consumer.json"}
            row["sharedInputsSha256"] = digest(json.dumps(common, sort_keys=True).encode("utf-8"))
            dump(private / "initial-files.json", before)
            key = (row["case"], row["rep"])
            other = comparisons.setdefault(key, row)
            if any(other[field] != row[field] for field in ("permissionsSha256", "sharedInputsSha256")):
                raise ValueError("paired task inputs or permissions differ")
            trial(cli, row, project, target, before, unseen, private)
            if "globalContext" in row and other.get("globalContext") != row["globalContext"]:
                row.update(status="INCONCLUSIVE", reason="paired global instruction evidence differs")
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            row.update(status="INCONCLUSIVE" if "cliExit" in row else "BLOCKED",
                       reason=str(error) if type(error) is ValueError else type(error).__name__)
        if row["status"] in {"BLOCKED", "INCONCLUSIVE"}:
            stop = row["reason"]
        print(row["case"], row["rep"], row["arm"], row["status"], flush=True)
        dump(work / "results.json", {"freezeSha256": digest((work / "freeze.json").read_bytes()), "rows": plan})
    dump(work / "results.json", {"freezeSha256": digest((work / "freeze.json").read_bytes()), "rows": plan})
    return int(any(row["status"] != "PASS" for row in plan))


if __name__ == "__main__":
    raise SystemExit(main())
