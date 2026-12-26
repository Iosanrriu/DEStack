"""Sanitize the Phase 1 OpenCode audit endpoints for per-run acceptance."""

import json
from pathlib import Path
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


def observe(repo, parent, session, api, case, core, check, blocked):
    location_result = api("/api/location")
    location = json.loads(location_result.stdout) if location_result.returncode == 0 else {}
    info = payload(api, f"/api/session/{session}")
    messages = payload(api, f"/api/session/{session}/message?limit=100")
    usage = payload(api, f"/api/experimental/session/{session}/context/usage")
    raw = payload(api, f"/api/experimental/session/{session}/context/raw?includePrompt=true")
    skills = payload(api, "/api/skill")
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
            if name == "read":
                path = source_label(request.get("path"), repo, parent)
                entry["path"] = path
                if status == "completed" and path and path.startswith(f"{core}/"):
                    file = repo / path
                    if file.is_file() and file.name == "SKILL.md":
                        lines = file.read_text(encoding="utf-8").strip().splitlines()
                        if (request.get("offset", 1) in (0, 1, None) and not metadata.get("truncated")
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
                entry["command"] = check if request.get("command") == check else "<other command>"
                entry["exit"] = metadata.get("exit")
            tools.append(entry)

    denial = None
    if blocked:
        # Same explicit-activation probe as the Phase 1 runbook, against this trial location.
        result = api(f"/api/experimental/session/{session}/skill", "--data",
                     json.dumps({"id": external, "resume": False}, separators=(",", ":")))
        response = result.stderr + result.stdout
        match = re.search(r"\b(403|404)\b", response)
        denial = int(match.group()) if result.returncode and match else (204 if not result.returncode else None)
        if result.returncode and "SkillNotFoundError" in response:
            denial = 404

    return {
        "locationMatches": Path(location.get("directory", "")).resolve() == repo.resolve(),
        "sessionMatches": usage.get("sessionID") == session and info.get("id") == session,
        "messageHistoryComplete": len(messages) < 100 and sum(m.get("type") == "user" for m in messages) == 1,
        "model": (usage.get("window") or {}).get("model") or next(
            (message["model"] for message in messages if message.get("model")), None),
        "agent": info.get("agent"),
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
        "compatibleMarker": bool(case.get("marker") and case["marker"] in final.splitlines()),
        "usage": {
            "estimatedTotal": usage.get("estimatedTotal"),
            "window": usage.get("window"),
            "compactionCount": usage.get("compactionCount"),
            "steps": [{key: step.get(key) for key in ("prompt", "input", "output", "reasoning", "cacheRead", "cacheWrite")}
                      for step in usage.get("steps", [])],
        },
    }


def assess_trace(evidence, case, corpus, core):
    mode = f"{core}/core/skills/destack-mode/SKILL.md"
    guide = f"{core}/docs/routing-guide.md"
    reads = evidence["completeLocalSkillReads"]
    tools = evidence["tools"]
    recovered = evidence["recoveredSkills"]
    external = case.get("external")
    announced = evidence["announcedSkills"]
    denied = evidence["intentionalDeny"]
    if not external:
        external_state = "not applicable"
    elif denied:
        external_state = "intentionally denied" if (
            external not in recovered and external not in announced
            and not evidence["resolvedSkills"].get(external)
            and evidence["activationProbeStatus"] in (403, 404)
        ) else "unproven denial"
    elif recovered.get(external) == f"fixture/external-skills/{external}/SKILL.md":
        external_state = "retrieved"
    else:
        external_state = "not retrieved"
    evidence["externalOutcome"] = external_state
    allowed_skills = {"destack-mode", external}
    unexpected_skill = any(skill not in allowed_skills for skill in recovered.keys() | set(evidence["manualActivations"]))
    unexpected_read = any(
        tool["name"] == "read" and (tool.get("path") or "").startswith(("fixture/", "~/", "<"))
        and tool["status"] == "completed" for tool in tools
    )
    principles = corpus["expected_principles"]
    permitted = {
        f"{core}/references/pstack/skills/{principle}/SKILL.md"
        for principle in principles + corpus["optional_principles"]
    }
    evidence["unnecessaryReferenceReads"] = sorted({
        tool["path"] for tool in tools if tool["name"] == "read" and tool["status"] == "completed"
        and (tool.get("path") or "").startswith(f"{core}/references/") and tool["path"] not in permitted
    })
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
                                and window.get("measured") is not None),
        "localInstructions": any(item["source"] == "AGENTS.md" for item in evidence["instructionSources"]),
        "localRouting": (mode in reads or recovered.get("destack-mode") == mode)
                        and any(tool.get("path") == guide and tool["status"] == "completed" for tool in tools),
        "relevantLocalPrinciples": all(f"{core}/references/pstack/skills/{p}/SKILL.md" in reads for p in principles),
        "restrictions": not (unexpected_read or unexpected_skill or unexpected_tool
                             or evidence["unnecessaryReferenceReads"]),
        "mandatoryCheckAfterEdit": bool(edit_indices and check_indices and max(check_indices) > max(edit_indices)),
        "externalCapability": external_state in {"retrieved", "intentionally denied", "not applicable"}
                              and (not case.get("marker") or evidence["compatibleMarker"]),
    }
