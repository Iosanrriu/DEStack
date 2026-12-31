"""Coordinator-owned OpenCode V2 session lifecycle and one opt-in HTTP route."""

import base64
from http.client import HTTPConnection
import json
from pathlib import Path
import re

from controls.context_governance import Blocked, Occupancy, encode, natural, require, text


class OpenCodeAPI:
    """Private loopback management API, with no proxy, redirect or implicit retry."""

    def __init__(self, port, directory, password):
        require(type(port) is int and 0 < port < 65536 and text(password), "invalid private OpenCode endpoint")
        self.port = port
        self.directory = str(Path(directory).resolve(strict=True))
        self.scope = f"127.0.0.1:{port}:{self.directory}"
        auth = base64.b64encode(f"opencode:{password}".encode()).decode("ascii")
        self.headers = {"authorization": f"Basic {auth}", "x-opencode-directory": self.directory,
                        "content-type": "application/json"}

    def request(self, method, path, body=None):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, encode(body).encode() if body is not None else None, self.headers)
            response = connection.getresponse()
            if method == "PATCH" and response.status == 204:
                return None
            if response.status != 200:
                raise RuntimeError(f"OpenCode {method} {path} returned HTTP {response.status}")
            return json.loads(response.read())["data"]
        finally:
            connection.close()


def _local_id(native_id):
    if not isinstance(native_id, str) or not re.fullmatch(r"ses_[0-9a-f]{32}", native_id):
        raise Blocked("unbound OpenCode session identity")
    return native_id[4:]


def _distinct_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON field")
        result[name] = value
    return result


def _invalid_constant(_):
    raise ValueError("non-JSON numeric constant")


class OpenCodeGovernance:
    """Keep this bridge, its API credentials and any sender outside model/tool access."""

    def __init__(self, run, api, window=None, *, measure=None, send=None):
        self.run = run
        self.api = api
        self.window = window
        self.measure = measure
        self.send = send

    def open(self, key, role, *, lane="root", replace=None):
        """Provision a root session, or resume a partially applied authorized rotation."""
        source = _local_id(replace) if replace is not None else None
        scope = self.api.scope
        local, handoff = self.run.open_session(key, role, lane=lane, replace=source, binding=scope)
        target = "ses_" + local
        if self.run.native_session(key, local, scope) == "active":
            return target
        if replace is not None:
            self._archive(replace)
        metadata = {"destackSession": local}
        location = {"directory": self.api.directory}
        expected = {"id": target, "title": f"DEStack {role}", "metadata": metadata, "location": location}
        native = self.api.request("POST", "/api/session", expected)
        if (any(native.get(field) != value for field, value in expected.items())
                or native.get("parentID") is not None or native.get("fork") is not None
                or native["time"].get("archived") is not None):
            raise Blocked("native session does not match the fresh reservation")
        path = f"/api/session/{target}"
        expected_inbox = []
        if handoff is not None:
            seed_id = "msg_" + local
            fields = ("version", "checkpoint", "objective", "acceptance", "decisions", "unresolved",
                      "completed", "next_action")
            seed = encode({field: handoff[field] for field in fields})
            if len(seed.encode()) > 32_768:
                seed = encode({field: handoff[field] for field in
                               ("version", "checkpoint", "objective", "acceptance", "next_action")})
            item = self.api.request("POST", path + "/synthetic",
                                    {"id": seed_id, "text": seed, "resume": False, "delivery": "queue"})
            if (item.get("id"), item.get("sessionID"), item.get("type"), item.get("delivery"),
                    item.get("payload", {}).get("text")) != (seed_id, target, "synthetic", "queue", seed):
                raise Blocked("native seed does not match the durable checkpoint")
            expected_inbox.append(item)
        if self.api.request("GET", path + "/context") or self.api.request("GET", path + "/inbox") != expected_inbox:
            raise Blocked("native session contains unexpected context or pending input")
        self.run.native_session(key, local, scope, activate=True)
        return target

    def _archive(self, native_id):
        path = f"/api/session/{native_id}"
        self.api.request("PATCH", path, {"archived": True})
        result = self.api.request("GET", path)
        if result.get("id") != native_id or result["time"].get("archived") is None:
            raise Blocked("OpenCode did not confirm archive")

    def finish(self, key, native_id):
        self.run.finish_session(key, _local_id(native_id), binding=self.api.scope)
        self._archive(native_id)

    def prompt(self, key, native_id, message_id, prompt):
        """Queue an authorized input after the handoff, using a stable OpenCode message ID."""
        local = _local_id(native_id)
        require(isinstance(message_id, str) and re.fullmatch(r"msg_[0-9A-Za-z]+", message_id) and text(prompt),
                "provide a stable OpenCode message ID and prompt")
        if self.run.native_session(key, local, self.api.scope) != "active":
            raise Blocked("OpenCode session has not finished provisioning")
        if self.window is None or self.measure is None or self.send is None:
            raise Blocked("OpenCode provider measurement and single-attempt transport are unavailable")
        return self.api.request("POST", f"/api/session/{native_id}/prompt",
                                {"id": message_id, "text": prompt, "delivery": "queue"})

    def dispatch(self, native_id, attempt, kind, path, wire, *, retry_of=None):
        """Admit only primary OpenAI-compatible Chat Completions on the bound runtime."""
        local = _local_id(native_id)
        if kind != "primary" or path != "/v1/chat/completions":
            raise Blocked("unsupported OpenCode request kind or HTTP route")
        if self.window is None or self.measure is None or self.send is None:
            raise Blocked("OpenCode provider measurement and single-attempt transport are unavailable")
        if not isinstance(wire, bytes):
            raise Blocked("expected immutable final HTTP request bytes")
        try:
            body = json.loads(wire, object_pairs_hook=_distinct_fields, parse_constant=_invalid_constant)
        except (ValueError, RecursionError) as error:
            raise Blocked("unreadable final HTTP request") from error
        if (not isinstance(body, dict) or body.get("model") != self.window.model
                or not natural(body.get("max_completion_tokens")) or body["max_completion_tokens"] == 0
                or type(body.get("n", 1)) is not int or body.get("n", 1) != 1
                or not isinstance(body.get("messages"), list)
                or {"max_tokens", "max_output_tokens", "previous_response_id"} & body.keys()):
            raise Blocked("cannot verify model and generation cap on the final HTTP request")

        def measure(final, window):
            measured = self.measure(final, window)
            if not isinstance(measured, Occupancy) or measured.reserve != body["max_completion_tokens"]:
                raise Blocked("measurement did not use the final request generation cap")
            return measured

        return self.run.dispatch(local, attempt, "task", wire, self.window, measure=measure,
                                 send=self.send, retry_of=retry_of, binding=self.api.scope)
