"""Capture native OpenCode evidence without trusting skill name or inventory alone."""

from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from .artifacts import sha
from .projection import CHECK, DISCOVERY, canonical_file
from .trace import FILES, MUTATIONS, SCHEMA
from distribution.opencode.evaluation.evidence import file_access, is_complete_read, tool_text


def canonical_origin(project, source):
    if not isinstance(source, str) or not source:
        return None
    if source.startswith("file:"):
        uri = urlsplit(source)
        if uri.netloc or uri.query or uri.fragment:
            return "<external-source>"
        source = unquote(uri.path)
        if re.match(r"^/[A-Za-z]:", source):
            source = source[1:]
    elif "://" in source:
        return "<external-source>"
    path = Path(source)
    if not path.is_absolute():
        path = project / path
    try:
        relative = path.relative_to(project).as_posix()
        canonical_file(project, relative)
    except (OSError, ValueError, RuntimeError):
        return "<external-source>"
    return relative


def activation(project, projection, skill, source, output):
    """Hash the body parsed from the returned envelope, never fabricate a hash."""
    origin = canonical_origin(project, source)
    event = {"skillId": skill, "origin": origin, "sourceSha256": None,
             "deliveredContentSha256": None, "deliveredBodyVerified": False,
             "manifestSha256": projection["manifestSha256"]}
    if not origin or origin.startswith("<"):
        return event
    try:
        data = canonical_file(project, origin).read_bytes()
    except (ValueError, OSError):
        return event
    event["sourceSha256"] = sha(data)
    # Require a complete envelope, including the path attached to this response.
    # The inventory path, captured separately, is not a substitute.
    envelope = re.fullmatch(
        r'<skill_content name="([^"\n]+)">\n(.*?)\nBase directory for this skill: ([^\n]+)\n'
        r'(?:[^\n]*\n)*?</skill_content>\s*', output.replace("\r\n", "\n"), re.S,
    )
    if envelope is None or envelope[1] != skill:
        return event
    base = envelope[3].rstrip("/") + "/SKILL.md"
    if canonical_origin(project, base) != origin:
        return event
    event["deliveredContentSha256"] = sha(envelope[2].strip().encode("utf-8"))
    allowed = projection["skills"].get(skill, {})
    event["deliveredBodyVerified"] = (event["deliveredContentSha256"] == allowed.get("bodySha256"))
    return event


def capture(project, frozen, messages, info, location, raw, initial_sql, *, event_count):
    """Normalize a single API snapshot; preserve unsuccessful calls and event order."""
    events = []
    session = frozen["sessionId"]
    project_id = frozen["projectId"]
    resolution = frozen["projection"]
    changed_sql = False
    for message in reversed(messages):
        parts = [message] if message.get("type") == "skill" else (
            message.get("content", []) if message.get("type") == "assistant" else []
        )
        for part in parts:
            if part.get("type") not in {"skill", "tool"}:
                continue
            manual = part["type"] == "skill"
            state = part.get("state") or {}
            request = state.get("input") or {}
            metadata = state.get("metadata") or {}
            tool = part.get("name") if not manual else None
            status = "completed" if manual else state.get("status")
            output = part.get("text", "") if manual else tool_text(state)
            event = {"eventId": part.get("id"), "index": len(events), "sessionId": info.get("id"),
                     "projectId": info.get("projectID"), "channel": "manual" if manual else "tool",
                     "tool": tool, "status": status}
            if status == "error":
                # An error with text content needs independent examination;
                # a parser must not assume that partial tool output is harmless.
                event["returnedExternalBytes"] = not (output == "" and not state.get("content"))
            elif manual or tool == "skill":
                skill = part.get("skill") if manual else request.get("id")
                source = metadata.get("path") or (part.get("metadata") or {}).get("path")
                if not source:
                    base = re.search(r"(?m)^Base directory for this skill: (.+)$", output.replace("\r\n", "\n"))
                    if base:
                        source = base[1].rstrip("/\\") + "/SKILL.md"
                event.update(activation(project, resolution, skill, source, output))
            elif tool in FILES:
                access = file_access(tool, request, output, project, project.parent)
                paths = [access.get("path"), *access.get("searchRoots", []), *access.get("matches", [])]
                paths = list(dict.fromkeys(paths))
                event.update(paths=paths, scopeKnown=not access.get("scopeUnknown")
                             and (tool != "read" or access.get("matches") == paths))
                if tool == "read" and len(paths) == 1 and isinstance(paths[0], str):
                    path = paths[0]
                    try:
                        # A pre-edit SQL read must be verified against frozen
                        # bytes, not against the final working copy.
                        candidate = initial_sql if path == "reconcile.sql" and not changed_sql else canonical_file(project, path)
                        if is_complete_read(candidate, request, output.replace("\r\n", "\n").removesuffix("\r"), metadata):
                            event.update(complete=True, readSha256=sha(candidate.read_bytes()))
                    except (OSError, ValueError, RuntimeError):
                        pass
            elif tool in MUTATIONS:
                patch = request.get("patchText") or request.get("patch") or request.get("text") or ""
                if tool == "patch":
                    paths = re.findall(r"(?m)^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", patch)
                else:
                    paths = [request.get("filePath") or request.get("path")]
                event["paths"] = [canonical_origin(project, path) if path else None for path in paths]
                changed_sql |= "reconcile.sql" in event["paths"]
                for target in ("review_before.json", "review_after.json"):
                    if target not in event["paths"]:
                        continue
                    body = request.get("content") if tool == "write" else None
                    if tool == "patch":
                        hunk = re.search(rf"(?m)^\*\*\* Add File: {re.escape(target)}\n((?:\+[^\n]*\n)+)", patch)
                        if hunk:
                            body = "".join(line[1:] for line in hunk[1].splitlines(keepends=True))
                    if isinstance(body, str):
                        event["writtenSha256"] = sha(body.encode("utf-8"))
            elif tool == "shell":
                command = request.get("command")
                event.update(command=command if command in {CHECK, DISCOVERY} else "<other command>",
                             exit=metadata.get("exit"))
                if command == DISCOVERY:
                    event["domainDescriptorObserved"] = "data-engineering.skill.sql-business-grain-reconciliation" in output
            events.append(event)
    # The caller cross-checks CLI stream IDs/count against native history.
    location_matches = (
        Path(location.get("directory", "")).resolve() == project.resolve()
        and Path((info.get("location") or {}).get("directory", "")).resolve() == project.resolve()
    )
    complete = (len(messages) < 100 and sum(m.get("type") == "user" for m in messages) == 1
                and raw.get("sessionID") == session and len(events) == event_count)
    return {"schema": SCHEMA, "sessionId": session, "projectId": project_id,
            "historyComplete": complete, "locationMatches": location_matches,
            "eventCount": event_count, "events": events,
            "activationSummary": [{"eventId": event["eventId"], "channel": event["channel"], "skillId": event["skillId"]}
                                  for event in events if event["status"] == "completed"
                                  and (event["channel"] == "manual" or event["tool"] == "skill")]}
