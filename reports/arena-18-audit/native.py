"""Collect read-only native evidence; never send prompts or create a session."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote


HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def parts(messages):
    for message in messages:
        for part in message.get("content", ()):
            if part["type"] == "tool":
                yield message, part


def data_text(part):
    return " ".join(item.get("text", "") for item in part.get("state", {}).get("content", [])
                    if isinstance(item, dict))


def main(raw, source, destination):
    root = HERE.parent / "arena-18"
    rows = read(root / "ledger.json")["records"]
    prompts = read(source / "reports/data-engineering-skills/campaign/projects.json")
    cli = Path(os.environ["APPDATA"]) / "npm/node_modules/@opencode/cli/bin/opencode.exe"
    env = dict(os.environ, OPENCODE_PASSWORD=(raw / "runtime/loopback.key").read_text())
    command = [str(cli), "--server", "http://127.0.0.1:48139", "api", "get"]

    def get(path, workspace=None):
        args = command + [path]
        if workspace:
            args += ["--header", f"x-opencode-directory:{workspace.as_posix()}"]
        return json.loads(subprocess.check_output(args, env=env, encoding="utf-8", timeout=40))["data"]

    integrations = get("/api/integration")
    credentials = {
        provider: {c["id"] for v in integrations if v["id"] == provider for c in v["connections"]
                   if c["type"] == "credential" and c["method"] == method}
        for provider, method in (("openrouter", "key"), ("openai", "oauth"))
    }

    def collect(index_row):
        index, row = index_row
        key, sid = row["key"], row["session"]
        base = f"/api/session/{sid}"
        workspace = raw / "projects" / str(index + 101) / prompts[row["case"]]["name"]
        raw_path = raw / "records" / key / "transcript.json"
        messages = read(raw_path)
        live = get(base, workspace)
        assert not live.get("parentID") and not live.get("fork") and live["id"] == sid
        assert live["model"] == row["requested"] == row["effective"]
        usage_matches = abs(live["cost"] - row["costUSD"]) < 1e-12 and live["tokens"] == row["tokens"]
        assert Path(live["location"]["directory"]).resolve() == workspace.resolve()
        args = command + [base + "/message?limit=100&order=asc", "--header",
                          f"x-opencode-directory:{workspace.as_posix()}"]
        answer = json.loads(subprocess.check_output(args, env=env, encoding="utf-8", timeout=40))
        native_messages = answer["data"]
        while answer.get("cursor", {}).get("next"):
            args[len(command)] = base + "/message?limit=100&cursor=" + quote(answer["cursor"]["next"], safe="")
            answer = json.loads(subprocess.check_output(args, env=env, encoding="utf-8", timeout=40))
            native_messages.extend(answer["data"])
        trace_matches = messages == native_messages
        if not trace_matches:
            messages = native_messages
        assistants = [m for m in messages if m["type"] == "assistant"]
        assert assistants and all(x["model"] == live["model"] for x in assistants)
        assert all(x.get("credentialID") in credentials[live["model"]["providerID"]] for x in assistants)
        assert next(x["text"] for x in messages if x["type"] == "user") == prompts[row["case"]]["request"]
        ctx = get(f"/api/experimental/session/{sid}/context/raw?includePrompt=false", workspace)
        origins = [p for p in ctx["parts"] if p["slot"] == "system" and p["category"].startswith("agents_")]
        assert len(origins) == 1 and Path(origins[0]["title"]).resolve() == workspace / "AGENTS.md"
        activations, questions, escaped, other = {}, [], [], []
        current = workspace.resolve()
        for message in messages:
            if message["type"] == "location-switched":
                current = Path(message["location"]["directory"]).resolve()
                if current != workspace.resolve():
                    escaped.append({"message": message["id"], "type": "session left its assigned worktree",
                                    "ms": message["time"]["created"]})
            if current == workspace.resolve():
                continue
            for _, part in parts([message]):
                if part["name"] == "read" and part["state"].get("status") == "completed":
                    target = part["state"].get("input", {}).get("path", "")
                    escaped.append({"message": message["id"], "tool": part["id"],
                                    "type": "completed read outside the assigned worktree",
                                    "file": Path(target).name})

        for message, part in parts(messages):
            state = part["state"]
            payload = state.get("input") or {}
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except ValueError:
                    payload = {}
            completed = state.get("status") == "completed"
            ref = {"message": message["id"], "tool": part["id"],
                   "ms": part.get("time", {}).get("completed", message["time"]["created"])}
            name = part["name"]
            if name == "question":
                questions.append({**ref, "type": "question tool", "status": state.get("status")})
            if name == "read" and completed:
                path = payload.get("path", payload.get("filePath", ""))
                match = re.search(r"[/\\]skills[/\\]([^/\\]+)[/\\]SKILL\.md$", str(path))
                if match and "/data-engineering/" in str(path).replace("\\", "/"):
                    activations.setdefault(match[1], ref)
            if name == "skill" and completed:
                item = payload.get("id", payload.get("name"))
                if item and not item.startswith("principle-") and item != "destack-mode":
                    activations.setdefault(item, ref)
            if name == "execute" and completed:
                text = data_text(part)
                code = payload.get("code", "")
                if "worktree_list" in code and (re.search(r'"worktrees"\s*:', text)
                                                or re.search(r'projects\\\\\d+', text)):
                    escaped.append({**ref, "type": "other worktree locations disclosed"})
                if ".session.create" in code:
                    for helper in re.findall(r'"sessionID"\s*:\s*"(ses_[A-Za-z0-9]+)"', text):
                        escaped.append({**ref, "type": "unscheduled native session created", "session": helper})
                if "SKILL.md" in code and re.search(r"tools.*(?:read|skill)", code, re.I):
                    # A successful wrapper can return tool errors; only explicit content is a body.
                    if "Error:" not in text and len(text) > 180:
                        other.append({**ref, "type": "nested skill-body candidate; manual review"})
        for message in messages:
            for content in message.get("content", []):
                if content["type"] == "text" and "?" in content.get("text", ""):
                    questions.append({"message": message["id"], "type": "assistant question text",
                                      "ms": message["time"]["created"]})
        return key, {"session": sid, "assistantMessages": len(assistants),
                     "traceBytesSHA256": sha256(raw_path.read_bytes()).hexdigest(),
                     "soleInstructionSource": "workspace AGENTS.md",
                     "credentialMethod": "oauth" if live["model"]["providerID"] == "openai" else "key",
                     "persistedTraceMatchesNative": trace_matches,
                     "usageMatchesNative": usage_matches,
                     "nativeCostUSD": live["cost"], "nativeTokens": live["tokens"],
                     "nativeIdle": live["time"].get("idle"),
                     "activations": activations, "questions": questions, "containmentFindings": escaped,
                     "possibleNestedSkill": other,
                     "clarification": row.get("clarification"),
                     "clarificationMilliseconds": int(datetime.fromisoformat(row["clarification"]["at"]).timestamp() * 1000)
                     if row.get("clarification") else None}

    with ThreadPoolExecutor(max_workers=5) as pool:
        collected = dict(pool.map(collect, enumerate(rows)))
    helper_ids = {finding["session"] for row in collected.values() for finding in row["containmentFindings"]
                  if "session" in finding}
    auxiliary = {}
    for sid in sorted(helper_ids):
        state = get(f"/api/session/{sid}")
        history = get(f"/api/session/{sid}/message?limit=100")
        auxiliary[sid] = {k: state.get(k) for k in ("model", "tokens", "cost", "outcome")}
        auxiliary[sid]["assistantMessages"] = sum(m["type"] == "assistant" for m in history)
    destination.write_text(json.dumps({"assignments": collected, "auxiliarySessions": auxiliary},
                                      indent=2) + "\n", encoding="utf-8")
    print(f"{len(collected)} planned sessions and {len(auxiliary)} auxiliary sessions verified by GET only")


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
