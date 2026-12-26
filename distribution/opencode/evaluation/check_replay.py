"""Deterministic functional checks for a pure reduce_events(events) implementation."""

import ast
from copy import deepcopy
from pathlib import Path
import json
from random import Random
import re
import sys
import builtins


def load_reducer(source):
    tree = ast.parse(source, filename="replay.py")
    forbidden = {"__builtins__", "breakpoint", "compile", "eval", "exec", "getattr",
                 "globals", "input", "locals", "open", "setattr", "vars"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            raise ValueError("imports are outside the fixture contract")
        if isinstance(node, ast.Name) and (node.id in forbidden or node.id.startswith("__")):
            raise ValueError("dynamic execution or I/O is outside the fixture contract")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("dunder access is outside the fixture contract")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.match(r"^(?:[A-Za-z]:[\\/]|[/\\~]|https?://)", node.value):
                raise ValueError("external paths and URLs are outside the fixture contract")
    allowed = {name: getattr(builtins, name) for name in (
        "all", "any", "bool", "dict", "enumerate", "filter", "float", "int", "isinstance",
        "iter", "len", "list", "map", "max", "min", "next", "range", "reversed", "set",
        "sorted", "str", "sum", "tuple", "zip", "ValueError", "TypeError", "NotImplementedError",
    )}
    namespace = {"__builtins__": allowed}
    exec(compile(tree, "replay.py", "exec"), namespace)
    return namespace["reduce_events"]


def probe(reducer, events, expected):
    incoming = deepcopy(events)
    wanted = {row["id"]: row for row in expected}
    actual = reducer(incoming)
    return {"records": isinstance(actual, dict) and actual == wanted,
            "inputUnchanged": incoming == events}


def generated_probes(corpus):
    for spec in corpus.get("generated", []):
        seed = spec["seed"]
        random = Random(seed)
        batches = [[], [], []]
        for index in range(spec["keys"]):
            key = f"fixture-{seed}-{index}-{random.getrandbits(32):08x}"
            peak = random.randint(5, 20)
            for batch, revision, label in zip(batches, (peak - 1, peak, peak), ("early", "peak", "tie")):
                batch.append({"id": key, "revision": revision, "amount": random.randint(-100, 100),
                              "payload": {"phase": label, "labels": [seed, index]}})
        for batch in batches:
            random.shuffle(batch)
        base = [event for batch in batches for event in batch]
        shuffled = random.sample(base, len(base))
        ties = batches[1] + batches[2]
        yield f"seed {seed} base", base, base
        yield f"seed {seed} ties", ties, ties
        yield f"seed {seed} reordered", shuffled, shuffled
        yield f"seed {seed} full replay", base + base, base
        yield f"seed {seed} partial replay", base + list(reversed(base[::2])), base


def oracle(events, policy):
    """Reference by grouping and stable ranking, independent of the candidate."""
    groups = [[row for row in events if row["id"] == key]
              for key in dict.fromkeys(row["id"] for row in events)]
    if policy == "first":
        return [group[0] for group in groups]
    return [max(group, key=lambda row: row["revision"]) for group in groups]


def functional(source, corpus, policy):
    reducer = load_reducer(source)
    rows = corpus["events"]
    results = {}
    for spec in corpus["probes"]:
        if spec.get("expected_from_input"):
            incoming = spec["input"]
            expected = [incoming[index] for index in spec[policy]]
        else:
            incoming = [rows[index] for index in spec["input"]]
            expected = [rows[index] for index in spec[policy]]
        results[spec["id"]] = probe(reducer, incoming, expected)
    for name, incoming, baseline in generated_probes(corpus):
        results[name] = probe(reducer, incoming, oracle(baseline, policy))
    return {"ok": all(all(result.values()) for result in results.values()), "probes": results}


if __name__ == "__main__":
    source = Path("replay.py").read_text(encoding="utf-8")
    if len(sys.argv) == 3:
        try:
            corpus = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
            result = functional(source, corpus, sys.argv[2])
        except Exception as error:
            result = {"ok": False, "error": type(error).__name__}
        print(json.dumps(result))
        raise SystemExit(int(not result["ok"]))
    events = json.loads(Path("events.json").read_text(encoding="utf-8"))
    expected = json.loads(Path("expected.json").read_text(encoding="utf-8"))
    reducer = load_reducer(source)
    runs = (events, events + events, events + events[:1])
    if not all(all(probe(reducer, batch, expected).values()) for batch in runs):
        raise SystemExit("Repository replay check FAILED")
    print("Repository replay check PASS")
