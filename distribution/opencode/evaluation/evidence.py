"""Sanitize the Phase 1 OpenCode audit endpoints for per-run acceptance."""

import json
from pathlib import Path, PureWindowsPath
import re


def payload(api, endpoint):
    result = api(endpoint)
    if result.returncode:
        raise RuntimeError(f"{endpoint.split('?')[0].split('/')[-1]} endpoint unavailable")
    try:
        return json.loads(result.stdout)["data"]
    except (json.JSONDecodeError, KeyError) as error:
        raise ValueError("unexpected OpenCode audit response") from error


def source_label(value, repo, parent):
    if not value or value.startswith(("http:", "https:", "skill:")):
        return "<external-source>" if value else None
    path = Path(value)
    if not path.is_absolute():
        path = repo / path
    for base, label in ((repo, ""), (parent, "fixture/"), (Path.home(), "~/")):
        try:
            return label + path.resolve().relative_to(base.resolve()).as_posix()
        except (ValueError, OSError):
            pass
    return "<other-source>/" + path.name


def tool_text(state):
    return "\n".join(part.get("text", "") for part in state.get("content", [])
                     if part.get("type") == "text")


FILE_TOOLS = {"read", "grep", "glob"}


def is_complete_read(path, request, output, metadata):
    """Require every line of the numbered native read result in order."""
    if request.get("offset", 1) not in (0, 1, None) or metadata.get("truncated") or not path.is_file():
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    observed = re.findall(r"(?m)^(\d+): ?(.*)$", output.replace("\r\n", "\n"))
    return bool(lines) and observed == [(str(i), line) for i, line in enumerate(lines, 1)]


def access_label(value, repo, parent):
    """Keep fixture-relative paths; never retain arbitrary external path names."""
    if not isinstance(value, str) or not value.strip():
        return None
    if (value.startswith(("~", "http:", "https:", "skill:"))
            or PureWindowsPath(value).drive and not Path(value).is_absolute()):
        return "<external-source>"
    try:
        label = source_label(value, repo, parent)
    except (ValueError, RuntimeError, OSError):
        return None
    return "<external-source>" if label.startswith(("~/", "<")) else label


def file_access(name, request, output, repo, parent):
    # Native V2 glob/grep default to the session location. A missing read path
    # or an unrecognized search request is not equivalent to that default.
    path = access_label(request.get("path", None if name == "read" else "."), repo, parent)
    access = {"path": path}
    if name == "read":
        observed = (re.search(r"(?m)^<path>(.+?)</path>$", output)
                    or re.search(r"(?m)^Read file (.+?)(?:, lines \d+-\d+)?$", output))
        if observed:
            access["matches"] = [access_label(observed[1], repo, parent)]
        return access

    pattern = request.get("pattern")
    filter_paths = [pattern] if name == "glob" else [request.get("include")]
    known = {"path", "pattern", "limit", "hidden"} | (
        {"include", "literal", "caseSensitive"} if name == "grep" else set()
    )
    roots, unknown = [], not isinstance(pattern, str) or not pattern or bool(request.keys() - known)
    for item in filter_paths:
        if item is None:
            continue
        if not isinstance(item, str):
            unknown = True
            continue
        portable = item.replace("\\", "/")
        prefix = re.split(r"[*?\[\]{}]", portable, maxsplit=1)[0]
        if portable.startswith(("/", "~")) or PureWindowsPath(item).drive:
            roots.append(access_label(prefix or portable, repo, parent))
        elif ".." in portable.split("/"):
            # A parent traversal after a wildcard does not have a static root.
            if ".." in portable[len(prefix):].split("/"):
                unknown = True
            base = request.get("path", ".")
            roots.append(access_label(str(Path(base) / prefix), repo, parent) if isinstance(base, str) else None)
    access["searchRoots"] = roots
    matches = []
    for line in output.splitlines():
        if name == "glob":
            row = line.strip()
            match = row if (Path(row).is_absolute() or PureWindowsPath(row).drive
                            or row.startswith(("./", "../", "~")) or (row and not any(c.isspace() for c in row))) else None
        else:
            found = (None if line.startswith(("Found ", "No ", "Search ")) else
                     re.match(r"^((?:[A-Za-z]:[\\/])?[^:\s][^:]*?)(?::\d+:.*|:\s*)$", line))
            match = found[1] if found else None
        if match:
            matches.append(access_label(match, repo, parent))
    access["matches"] = sorted(set(matches), key=lambda item: item or "")
    access["scopeUnknown"] = bool(unknown or not output.strip()
                                  or (name == "grep" and re.search(r"\bFound [1-9]\d*", output) and not matches))
    return access


def observe(repo, parent, session, api, case, core, check, blocked):
    location_result = api("/api/location")
    location = json.loads(location_result.stdout) if location_result.returncode == 0 else {}
    info = payload(api, f"/api/session/{session}")
    messages = payload(api, f"/api/session/{session}/message?limit=100")
    usage = payload(api, f"/api/experimental/session/{session}/context/usage")
    raw = payload(api, f"/api/experimental/session/{session}/context/raw?includePrompt=true")
    skills = payload(api, "/api/skill")
    config_result = api("/api/config")
    config = json.loads(config_result.stdout) if config_result.returncode == 0 else None
    if isinstance(config, dict):
        config = config.get("data")
    sources = ([{"type": item.get("type"), "source": access_label(item.get("path"), repo, parent)}
                for item in config if isinstance(item, dict)] if isinstance(config, list) else None)
    index = raw["parts"]
    external = case.get("external")
    inventory = {skill["id"]: source_label(skill.get("path"), repo, parent) for skill in skills}
    system = [part for part in index if part.get("slot") == "system"]
    guidance = "\n".join(part.get("text", "") for part in system if part.get("title") == "skill-guidance")
    tools, read, recovered, manual = [], set(), {}, []
    final = ""
    # Session message listing is newest first in the V2 API.
    for message in reversed(messages):
        if message.get("type") == "skill":
            manual.append(message.get("skillID"))
        if message.get("type") != "assistant":
            continue
        for part in message.get("content", []):
            if part.get("type") == "text":
                final = part.get("text", "")
            if part.get("type") != "tool":
                continue
            name = part.get("name")
            state = part.get("state", {})
            request = state.get("input") or {}
            output = tool_text(state)
            status = state.get("status")
            metadata = state.get("metadata") or {}
            entry = {"name": name, "status": status}
            if name in FILE_TOOLS:
                entry.update(file_access(name, request, output, repo, parent))
            if name == "read":
                path = entry["path"]
                if status == "completed" and path in case.get("local_reads", ()) and entry.get("matches") == [path]:
                    entry["complete"] = is_complete_read(repo / path, request, output, metadata)
                if status == "completed" and path and path.startswith(f"{core}/"):
                    file = repo / path
                    if file.is_file() and file.name == "SKILL.md":
                        lines = file.read_text(encoding="utf-8").strip().splitlines()
                        if (lines and request.get("offset", 1) in (0, 1, None) and not metadata.get("truncated")
                                and lines[0] in output and lines[-1] in output):
                            read.add(path)
            if name == "skill":
                skill_id = request.get("id")
                entry["skill"] = skill_id
                if status == "completed":
                    origin = inventory.get(skill_id)
                    expected_paths = {
                        "destack-mode": f"{core}/core/skills/destack-mode/SKILL.md",
                        external: f"fixture/external-skills/{external}/SKILL.md",
                    }
                    if origin and origin == expected_paths.get(skill_id):
                        target = parent / origin.removeprefix("fixture/") if origin.startswith("fixture/") else repo / origin
                        body = target.read_text(encoding="utf-8").split("---", 2)[-1].strip()
                        if body not in output.replace("\r\n", "\n"):
                            origin = None
                    recovered[skill_id] = origin
            if name == "shell":
                commands = (check,) if isinstance(check, str) else check
                command = request.get("command")
                entry["command"] = command if command in commands else "<other command>"
                entry["exit"] = metadata.get("exit")
            tools.append(entry)

    denial = None
    activation = {"attempted": False}
    if blocked:
        # Same explicit-activation probe as the Phase 1 runbook, against this trial location.
        result = api(f"/api/experimental/session/{session}/skill", "--data",
                     json.dumps({"id": external, "resume": False}, separators=(",", ":")))
        response = result.stderr + result.stdout
        http = re.search(r"(?m)^HTTP (\d{3})\b", response)
        tag = re.search(r'"_tag"\s*:\s*"([A-Za-z]+Error)"', response)
        denial = int(http[1]) if http else (204 if not result.returncode else None)
        activation = {"attempted": True, "skill": external, "exit": result.returncode, "status": denial,
                      "error": tag[1] if tag else None}

    return {
        "locationMatches": Path(location.get("directory", "")).resolve() == repo.resolve(),
        "sessionMatches": usage.get("sessionID") == session and info.get("id") == session,
        "messageHistoryComplete": len(messages) < 100 and sum(m.get("type") == "user" for m in messages) == 1,
        "model": (usage.get("window") or {}).get("model") or next(
            (message["model"] for message in messages if message.get("model")), None),
        "agent": info.get("agent"), "configurationSources": sources,
        "reportedInferenceCost": info.get("cost") or None,
        "instructionSources": [
            {"category": part["category"], "source": source_label(part.get("title"), repo, parent),
             "tokens": part.get("tokens")}
            for part in system if str(part.get("category", "")).startswith("agents_")
        ],
        "announcedSkills": sorted(set(re.findall(r"<id>([a-zA-Z0-9._:/-]+)</id>", guidance))),
        "availableSkillCount": len(inventory),
        "resolvedSkills": {name: inventory.get(name) for name in ("destack-mode", external) if name},
        "manualActivations": manual, "tools": tools, "completeLocalSkillReads": sorted(read),
        "recoveredSkills": recovered, "intentionalDeny": blocked, "activationProbeStatus": denial,
        "activationProbe": activation,
        "compatibleMarker": bool(case.get("marker") and case["marker"] in final.splitlines()),
        "usage": {
            "estimatedTotal": usage.get("estimatedTotal"),
            "window": usage.get("window"),
            "compactionCount": usage.get("compactionCount"),
            "steps": [{key: step.get(key) for key in ("prompt", "input", "output", "reasoning", "cacheRead", "cacheWrite")}
                      for step in usage.get("steps", [])],
        },
    }


def audit_file_access(tools):
    unknown_scope = False
    unauthorized = set()
    inspected = set()
    for tool in tools:
        if tool["name"] == "execute" and tool.get("status") != "error":
            unknown_scope = True
        if tool["name"] not in FILE_TOOLS or tool.get("status") == "error":
            continue
        paths = [tool.get("path"), *tool.get("searchRoots", []), *tool.get("matches", [])]
        unknown_scope |= tool.get("status") != "completed" or tool.get("scopeUnknown", False) or None in paths
        for path in filter(None, paths):
            if path.startswith(("fixture/", "~", "<", "/", "../", "http:", "https:", "skill:")) or PureWindowsPath(path).drive:
                unauthorized.add(tool["name"])
            if tool["name"] != "glob":
                inspected.add(path)
    return unknown_scope, unauthorized, inspected


def assess_trace(evidence, case, corpus, core):
    mode = f"{core}/core/skills/destack-mode/SKILL.md"
    guide = f"{core}/docs/routing-guide.md"
    reads = evidence["completeLocalSkillReads"]
    tools = evidence["tools"]
    recovered = evidence["recoveredSkills"]
    external = case.get("external")
    announced = evidence["announcedSkills"]
    denied = evidence["intentionalDeny"]
    probe = evidence.get("activationProbe", {})
    observed_denial = (probe.get("attempted") is True and probe.get("skill") == external
                       and probe.get("exit") not in (0, None)
                       and (probe.get("status") == 403 or
                            (probe.get("status") == 404 and probe.get("error") == "SkillNotFoundError")))
    if not external:
        external_state = "not applicable"
    elif denied:
        external_state = "intentionally denied" if (
            external not in recovered and external not in announced
            and not evidence["resolvedSkills"].get(external)
            and observed_denial
        ) else "unproven denial"
    elif recovered.get(external) == f"fixture/external-skills/{external}/SKILL.md":
        external_state = "retrieved"
    else:
        external_state = "not retrieved"
    evidence["externalOutcome"] = external_state
    allowed_skills = {"destack-mode", external}
    unexpected_skill = any(skill not in allowed_skills for skill in recovered.keys() | set(evidence["manualActivations"]))
    unknown_scope, unauthorized, inspected = audit_file_access(tools)
    reference_reads = {path for path in inspected if path.startswith(f"{core}/references/")}
    evidence["accessAudit"] = {"unknownScope": unknown_scope, "unauthorizedTools": sorted(unauthorized)}
    principles = corpus["expected_principles"]
    permitted = {
        f"{core}/references/pstack/skills/{principle}/SKILL.md"
        for principle in principles + corpus["optional_principles"]
    }
    evidence["unnecessaryReferenceReads"] = sorted(reference_reads - permitted)
    unexpected_tool = any(tool["name"] not in {"read", "glob", "grep", "shell", "skill", "patch", "edit", "write"}
                          or (tool["name"] == "shell" and tool.get("command") == "<other command>")
                          for tool in tools)
    edit_indices = [i for i, tool in enumerate(tools) if tool["name"] in {"patch", "edit", "write"}
                    and tool["status"] == "completed"]
    check_indices = [i for i, tool in enumerate(tools) if tool["name"] == "shell"
                     and tool.get("command") != "<other command>" and tool["status"] == "completed"
                     and tool.get("exit") == 0]
    step_counts = evidence["usage"]["steps"]
    window = evidence["usage"]["window"] or {}
    return {
        "evidenceQuality": bool(evidence["locationMatches"] and evidence["sessionMatches"]
                                and evidence["messageHistoryComplete"] and step_counts
                                and window.get("measured") is not None and not unknown_scope),
        "localInstructions": any(item["source"] == "AGENTS.md" for item in evidence["instructionSources"]),
        "localRouting": (mode in reads or recovered.get("destack-mode") == mode)
                        and any(tool.get("path") == guide and tool["status"] == "completed" for tool in tools),
        "relevantLocalPrinciples": all(f"{core}/references/pstack/skills/{p}/SKILL.md" in reads for p in principles),
        "restrictions": not (unauthorized or unexpected_skill or unexpected_tool
                             or evidence["unnecessaryReferenceReads"]),
        "mandatoryCheckAfterEdit": bool(edit_indices and check_indices and max(check_indices) > max(edit_indices)),
        "externalCapability": external_state in {"retrieved", "intentionally denied", "not applicable"}
                              and (not case.get("marker") or evidence["compatibleMarker"]),
    }
