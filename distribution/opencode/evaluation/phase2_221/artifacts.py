"""Byte-preserving helpers for phase 2.2.1 artifacts."""

import hashlib
import json
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def load(path):
    return Path(path).read_bytes()


def read_json(path):
    return json.loads(load(path))


def write_bytes(path, data):
    with Path(path).open("xb") as stream:
        stream.write(data)


def write_json(path, value):
    write_bytes(path, json_bytes(value))
