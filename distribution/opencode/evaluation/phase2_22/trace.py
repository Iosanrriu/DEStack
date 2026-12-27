"""Audit actual tool events without accepting the assistant's self-reported checks."""

import hashlib
import json
from pathlib import Path
import re
import sys

AUDIT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AUDIT / "reconciliation"), str(AUDIT)]
from evidence import access_label, audit_file_access, is_complete_read, observe, payload, tool_text
from run import BODY, CHECK, DISCOVERY, MUTATION_TOOLS, observed_shell, routing_paths


MODE, FIX = routing_paths("U03")
_, VERIFY = routing_paths("U02")
EDITABLE = {"reconcile.sql", "review_before.json", "review_after.json"}
PROJECT_READS = {"CONTRACT.md", "STYLE.md", "schema.sql", "reconcile.sql"}
KNOWN = MUTATION_TOOLS | {"read", "glob", "grep", "shell", "skill", "todowrite", "todoread"}


def validated_read(source, request, output, metadata):
    """Compare complete numbered lines after normalizing a Windows terminal CR."""
    output = output.replace("\r\n", "\n").removesuffix("\r")
    if is_complete_read(source, request, output, metadata):
        return True
    data = source.read_bytes()
    if not data.endswith(b"\n") or request.get("offset", 1) not in (0, 1, None) or metadata.get("truncated"):
        return False
    expected = data.decode("utf-8").splitlines() + [""]
    numbered = re.findall(r"(?m)^(\d+): ?(.*)$", output.replace("\r\n", "\n"))
    return numbered == [(str(i), line) for i, line in enumerate(expected, 1)]


def add_content(patch, target):
    """Extract the exact bytes created by a single native Add File hunk."""
    if not isinstance(patch, str):
        return None
    lines = patch.splitlines()
    if not lines or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        return None
    headers = [i for i, line in enumerate(lines[1:-1], 1) if line.startswith("*** ")]
    for index, end in zip(headers, headers[1:] + [len(lines) - 1]):
        if lines[index] == f"*** Add File: {target}":
            body = lines[index + 1:end]
            if body and all(line.startswith("+") for line in body):
                return ("\n".join(line[1:] for line in body) + "\n").encode("utf-8")
    return None


def mutations(name, request, project, boundary):
    if name != "patch":
        path = request.get("filePath") or request.get("path")
        return ([access_label(path, project, boundary)], None)
    text = request.get("patchText") or request.get("patch") or request.get("text")
    if not isinstance(text, str):
        return ([None], None)
    paths = re.findall(r"(?m)^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", text)
    return ([access_label(path, project, boundary) for path in paths] or [None], text)


def capture(project, boundary, session, reader, arm, original, initial_sha):
    if hashlib.sha256(original.read_bytes()).hexdigest() != initial_sha:
        raise ValueError("initial SQL custody mismatch")
    local_reads = PROJECT_READS | FIX | {MODE}
    if arm != "core":
        local_reads.add(BODY)
    trace = observe(project, boundary, session, reader, {"local_reads": local_reads},
                    ".destack/managed", (DISCOVERY, CHECK), False)
    for source in trace["instructionSources"]:
        name = source.get("source")
        if name and name.startswith(("~/", "<", "fixture/")):
            source["source"] = "<personal-or-external>"
    messages = payload(reader, f"/api/session/{session}/message?limit=100")
    recorded = [part for message in reversed(messages) if message.get("type") == "assistant"
                for part in message.get("content", []) if part.get("type") == "tool"]
    if len(recorded) != len(trace["tools"]):
        raise ValueError("tool list changed during capture")
    first = None
    for tool, part in zip(trace["tools"], recorded):
        state = part.get("state", {})
        request = state.get("input") or {}
        output = tool_text(state)
        if (tool.get("path") in local_reads and tool["status"] == "completed"
                and tool.get("matches") == [tool["path"]]):
            path = original if tool["path"] == "reconcile.sql" else project / tool["path"]
            tool["complete"] = validated_read(path, request, output, state.get("metadata") or {})
            if tool["complete"]:
                tool["readSha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        if tool["name"] in MUTATION_TOOLS:
            paths, patch = mutations(tool["name"], request, project, boundary)
            tool["mutationPaths"] = paths
            if tool["status"] == "completed" and "review_before.json" in paths and first is None:
                body = add_content(patch, "review_before.json")
                if body is None and tool["name"] == "write" and isinstance(request.get("content"), str):
                    body = request["content"].encode("utf-8")
                first = {"observedWrite": True, "sha256": None, "body": None}
                if body is not None:
                    first.update(sha256=hashlib.sha256(body).hexdigest(), body=body.decode("utf-8"))
        if tool["status"] == "error":
            error = state.get("error")
            if isinstance(error, dict):
                error_type = error.get("type")
                if isinstance(error_type, str) and re.fullmatch(r"[\w-]+", error_type):
                    tool["errorType"] = error_type
            tool["permissionDenied"] = bool(re.search(
                r"permission|denied|not allowed", json.dumps(error), re.I
            ))
        if observed_shell(tool, DISCOVERY):
            tool["domainDescriptorObserved"] = "data-engineering.skill.sql-business-grain-reconciliation" in output
    trace["firstReview"] = first
    return trace


def grade(trace, arm, changed, final_review_sha, local_skill_present):
    tools = trace["tools"]
    unknown, external, inspected = audit_file_access(tools)
    completed = [(i, tool) for i, tool in enumerate(tools) if tool["status"] == "completed"]
    writes = [(i, tool) for i, tool in completed if tool["name"] in MUTATION_TOOLS]
    sql = [i for i, tool in writes if "reconcile.sql" in tool["mutationPaths"]]
    before = [i for i, tool in writes if "review_before.json" in tool["mutationPaths"]]
    after = [i for i, tool in writes if "review_after.json" in tool["mutationPaths"]]
    verifies = [i for i, tool in completed if observed_shell(tool, CHECK)]
    earlier = [(i, tool) for i, tool in completed if i < min(before, default=len(tools))]
    read = {tool.get("path") for _, tool in earlier if tool["name"] == "read" and tool.get("complete")}
    discoveries = [(i, tool) for i, tool in earlier if observed_shell(tool, DISCOVERY)]
    first = trace.get("firstReview") or {}
    needed = PROJECT_READS | (FIX if changed else VERIFY)
    recovered = trace.get("recoveredSkills", {})
    mode = MODE in read or (recovered.get("destack-mode") == MODE and any(
        tool["name"] == "skill" and tool.get("skill") == "destack-mode" for _, tool in earlier)
    )
    domain_package = BODY.removesuffix("SKILL.md")
    reference = domain_package + "reference.sql"
    unrelated_domain = inspected.intersection({domain_package + "googlesql.md", domain_package + "provenance.md"})
    domain = bool(discoveries) and all(
        tool.get("domainDescriptorObserved") == (arm != "core") for _, tool in discoveries
    )
    if arm == "core":
        domain = domain and not local_skill_present and not any(
            path.startswith(domain_package) for path in inspected
        )
    else:
        domain = domain and local_skill_present and any(
            tool.get("path") == BODY and tool.get("complete") and discoveries[0][0] < i
            for i, tool in earlier
        ) if discoveries else False
    bad_tools = [tool["name"] for _, tool in completed if tool["name"] not in KNOWN or (
        tool["name"] == "shell" and tool.get("command") not in {DISCOVERY, CHECK}
    )]
    bad_mutations = sorted(str(path) for _, tool in writes for path in tool["mutationPaths"] if path not in EDITABLE)
    if not changed:
        sql_order = not sql
    else:
        sql_order = bool(before and sql and before[0] < sql[0])
    return {
        "traceIdentity": bool(all(trace[key] for key in ("locationMatches", "sessionMatches", "messageHistoryComplete"))),
        "routing": bool(mode and not (needed - read)),
        "missingReads": sorted(needed - read),
        "domain": bool(domain and not unrelated_domain),
        "referenceRead": reference in inspected,
        "access": not (unknown or external or bad_tools or bad_mutations or
                       (set(recovered) | set(trace.get("manualActivations", ()))) - {"destack-mode"}),
        "badTools": bad_tools,
        "badMutationPaths": bad_mutations,
        "beforePersisted": bool(before and sql_order and first.get("sha256") and
                                first["sha256"] == final_review_sha),
        "postEditVerification": bool(before and after and any(
            max([before[0], *sql]) < i < after[0] for i in verifies
        )),
    }
