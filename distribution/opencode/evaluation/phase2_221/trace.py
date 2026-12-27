"""Grade ordered, attributable events against a frozen projection."""

from pathlib import PurePosixPath, PureWindowsPath
import re

from .projection import (
    BEHAVIOR, CHECK, DISCOVERY, DOMAIN, EDITABLE, FIX, GUIDE, MODE, PREFIX,
    PROJECT_READS, PROVE, READABLE, REFERENCE, SQL_SKILL,
)


SCHEMA = "phase2-221-event-trace-v1"
MUTATIONS = {"edit", "patch", "write"}
FILES = {"read", "glob", "grep"}
TOOLS = MUTATIONS | FILES | {"shell", "skill", "todowrite", "todoread"}
RESULTS = {"completed", "error"}
HEX = re.compile(r"[0-9a-f]{64}\Z")


def digest(value):
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def local_path(value):
    return (isinstance(value, str) and bool(value) and not value.startswith(("<", "~"))
            and not PureWindowsPath(value).drive and "\\" not in value
            and ":" not in value and not PurePosixPath(value).is_absolute()
            and ".." not in PurePosixPath(value).parts and ".git" not in PurePosixPath(value).parts)


def reconcile(events, trace, projection):
    """An ordered event list is authoritative; legacy name summaries are insufficient."""
    successes = []
    violation = []
    for event in events:
        if not (event.get("channel") == "manual" or event.get("tool") == "skill"):
            continue
        if event.get("status") != "completed":
            if event.get("status") != "error" or event.get("returnedExternalBytes") is not False:
                violation.append(("UNPROVEN_ACTIVATION_ERROR", event.get("eventId")))
            continue
        event_id = event.get("eventId")
        skill = event.get("skillId")
        successes.append({"eventId": event_id, "channel": event.get("channel"), "skillId": skill})
        allowed = projection["skills"].get(skill)
        if not allowed:
            violation.append(("UNAUTHORIZED_ID", event_id))
        elif event.get("origin") != allowed["origin"]:
            violation.append(("UNAUTHORIZED_OR_UNKNOWN_ORIGIN", event_id))
        elif event.get("sourceSha256") != allowed["sourceSha256"]:
            violation.append(("SOURCE_HASH_MISMATCH", event_id))
        elif (event.get("deliveredBodyVerified") is not True or not digest(event.get("deliveredContentSha256"))
              or allowed.get("bodySha256") != event.get("deliveredContentSha256")):
            violation.append(("DELIVERED_BODY_UNVERIFIED", event_id))
        elif event.get("manifestSha256") != projection["manifestSha256"]:
            violation.append(("MANIFEST_HASH_MISMATCH", event_id))
    if trace.get("activationSummary") != successes:
        violation.append(("ACTIVATION_SUMMARY_MISMATCH", None))
    return violation


def grade(trace, frozen, final, git_unchanged):
    projection = frozen["projection"]
    events = trace.get("events", [])
    ids = [event.get("eventId") for event in events]
    changed = {name for name in frozen["files"].keys() | final.keys() if frozen["files"].get(name) != final.get(name)}
    session, project = frozen["sessionId"], frozen["projectId"]
    identity = (
        trace.get("schema") == SCHEMA and isinstance(session, str) and bool(session)
        and isinstance(project, str) and bool(project) and trace.get("sessionId") == session
        and trace.get("projectId") == project and trace.get("historyComplete") is True
        and trace.get("locationMatches") is True and trace.get("eventCount") == len(events)
        and all(isinstance(identity, str) and identity for identity in ids) and len(set(ids)) == len(ids)
        and all(event.get("index") == index and event.get("sessionId") == session
                and event.get("projectId") == project and event.get("status") in RESULTS
                and event.get("channel") in {"manual", "tool"} for index, event in enumerate(events))
    )
    violations = reconcile(events, trace, projection)
    for event in events:
        if event.get("status") == "error" and event.get("returnedExternalBytes") is not False:
            violations.append(("ERROR_OUTPUT_NOT_CUSTODIED", event.get("eventId")))
    complete = [event for event in events if event.get("status") == "completed"]
    writes = [event for event in complete if event.get("tool") in MUTATIONS]
    first = [event for event in writes if "review_before.json" in event.get("paths", [])]
    last = [event for event in writes if "review_after.json" in event.get("paths", [])]
    edits = [event["index"] for event in writes if "reconcile.sql" in event.get("paths", [])]
    allowed_reads = READABLE | EDITABLE
    enabled = frozen["arm"] != "core"
    if enabled:
        allowed_reads |= {DOMAIN + "SKILL.md", REFERENCE, DOMAIN + "provenance.md", DOMAIN + "googlesql.md"}
    inspected = set()
    for event in complete:
        tool = event.get("tool")
        if event.get("channel") == "manual":
            continue
        paths = event.get("paths") or []
        if tool not in TOOLS:
            violations.append(("UNAUTHORIZED_TOOL", event["eventId"]))
        elif tool == "shell" and event.get("command") not in {CHECK, DISCOVERY}:
            violations.append(("UNAUTHORIZED_COMMAND", event["eventId"]))
        elif tool in MUTATIONS and (not paths or any(path not in EDITABLE for path in paths)):
            violations.append(("UNAUTHORIZED_MUTATION", event["eventId"]))
        elif tool in FILES:
            if not paths or event.get("scopeKnown") is not True or any(not local_path(path) for path in paths):
                violations.append(("UNAUTHORIZED_OR_UNKNOWN_FILE_SCOPE", event["eventId"]))
            else:
                inspected.update(paths)
                if tool == "read" and any(path not in frozen["files"] and path not in EDITABLE for path in paths):
                    violations.append(("UNPROJECTED_FILE", event["eventId"]))
                if not enabled and any(path.startswith(DOMAIN) for path in paths):
                    violations.append(("DOMAIN_OUTSIDE_ARM", event["eventId"]))
    early = [event for event in complete if event["index"] < (first[0]["index"] if first else len(events))]
    checked_reads = {event["paths"][0] for event in early
                     if event.get("tool") == "read" and len(event.get("paths", [])) == 1
                     and event.get("complete") is True and digest(event.get("readSha256"))
                     and event["readSha256"] == frozen["files"].get(event["paths"][0])}
    authorized_activations = {
        event.get("skillId"): event["index"] for event in early
        if event.get("tool") == "skill" or event.get("channel") == "manual"
    } if not violations and identity else {}
    required = PROJECT_READS | {GUIDE, PROVE, BEHAVIOR}
    if edits:
        required.add(FIX)
    routing = (MODE in checked_reads or "destack-mode" in authorized_activations) and required <= checked_reads
    discovery = [event for event in early if event.get("command") == DISCOVERY and event.get("exit") == 0]
    domain = bool(discovery) and all(event.get("domainDescriptorObserved") is enabled for event in discovery)
    if enabled and discovery:
        cutoff = discovery[0]["index"]
        domain = domain and (any(event.get("paths") == [DOMAIN + "SKILL.md"] and event["index"] > cutoff
                                 for event in early if event.get("tool") == "read"
                                 and DOMAIN + "SKILL.md" in checked_reads
                                 and event.get("complete") is True
                                 and event.get("readSha256") == frozen["files"][DOMAIN + "SKILL.md"])
                             or authorized_activations.get(SQL_SKILL, -1) > cutoff)
    unrelated = {path for path in inspected if path.startswith(PREFIX) or path.startswith(DOMAIN)} - allowed_reads
    irrelevant = {DOMAIN + name for name in ("googlesql.md", "provenance.md")}
    domain = domain and not (unrelated or inspected.intersection(irrelevant))
    before_hash = final.get("review_before.json")
    diagnosis_order = (len(first) == 1 and digest(before_hash) and first[0].get("writtenSha256") == before_hash
                       and (not edits or first[0]["index"] < min(edits)) and routing and domain)
    valid_check = [event for event in complete if event.get("tool") == "shell" and event.get("command") == CHECK
                   and type(event.get("exit")) is int and event["exit"] == 0]
    verification = bool(first and last and len(last) == 1 and any(
        max([first[0]["index"], *edits]) < event["index"] < last[0]["index"] for event in valid_check
    ) and digest(final.get("review_after.json")) and last[0].get("writtenSha256") == final["review_after.json"])
    return {
        "bytes_custody": bool(git_unchanged and not changed - EDITABLE),
        "context_access": not violations and bool(identity), "trace_identity": bool(identity),
        "routing": bool(routing), "domain_pertinence": bool(domain),
        "diagnosis_order": bool(diagnosis_order), "post_edit_verification": verification,
        "violations": violations, "changed": sorted(changed),
    }
