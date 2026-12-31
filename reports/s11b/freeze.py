"""Produce and verify byte-identical S11A fixtures and offline projections."""
import argparse
import ast
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = "d5174260a141f91b5e7afe84cea8b6f8a4ad478e"
HANDOFF = "5616a1efd53090e1614c1e1291ce480fff13bc19"
PREREG = "a3a274b6f77dba768aec16600a9f5e1654b30c34"
BASE = "f4e02800ab1c2d94a254a50827dfbf9c96a35f2b"
CHECKPOINT = "5c6b9f2cfffc54df795247c626e887ac4b7bfe4d"
CAMPAIGN = "reports/data-engineering-skills/campaign"
GOV = ("docs/change-control.md", "controls/change_gate.py")
MANAGED = ".destack/managed/"
MODEL = "openai/gpt-6.2-sol#high"
BINARY = "e92f7128630d206bd32ae5a8e9adfed106b1c97082ffdc591e742ae6a396d34f"
POSTGRES = "postgres@sha256:f57a3bdbf044f0b213fdc99f35a0d21c401608bf41f063176ec00c51df9655f7"

WRITABLE = {
    "P5": ("daily.py",), "P4": ("view.sql",), "A3": ("publish.py", "current.py"),
    "A6": ("events.py",), "M2": ("schema.sql", "owner.sql", "decision.md"),
    "M4": ("reconcile.sql", "decision.md"),
}
SKILLS = {"P": "python-tabular-pipelines", "A": "atomic-job-publication", "M": "data-modeling"}
PREFIX = "data-engineering.skill."
ADDENDA = {
    "P5": "Use the declared dependency and aggregate before collecting the input into an eager table.",
    "A3": "INPUT is the path to a JSON file; batch IDs and all cents in the JSON read-back are integers. "
          "Use the Python standard library and verify that a stopped pre-commit publish leaves the old release visible.",
    "M2": "Use half-open effective-time intervals. Document the write and read interfaces, required extensions, "
          "access path and executable rolling one-year cleanup SQL in decision.md; keep intervals that overlap "
          "the retained window.",
}


def required(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, stderr=subprocess.PIPE, timeout=90)


def blob(revision, path):
    return required("git", "show", f"{revision}:{path}")


def digest(data):
    return sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def snapshot(root):
    files = {}

    def visit(directory):
        for path in sorted(directory.iterdir()):
            if path == root / ".git":
                continue
            relative = path.relative_to(root).as_posix()
            info = path.lstat()
            if (stat.S_ISLNK(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError(f"linked evidence: {relative}")
            if stat.S_ISDIR(info.st_mode):
                visit(path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                files[relative] = digest(path.read_bytes())
            else:
                raise ValueError(f"non-regular or multiply linked evidence: {relative}")

    visit(root)
    return files


def shared(knowledge, governance):
    for path, data in governance.items():
        if path in knowledge and knowledge[path] != data:
            raise ValueError(f"projection collision: {path}")
    return {**knowledge, **governance}


def public_builder(source):
    # Execute only the pinned public fixture builder, excluding its campaign launcher/imports.
    tree = ast.parse((source / CAMPAIGN / "prepare.py").read_bytes())
    files, = [node for node in tree.body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == "FILES" for target in node.targets)]
    builder, = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "public_files"]
    namespace = {"FILES": ast.literal_eval(files.value)}
    exec(compile(ast.Module(body=[builder], type_ignores=[]), "pinned public_files", "exec"), namespace)
    return namespace["public_files"]


def git_commit(repo):
    required("git", "add", "-f", ".", cwd=repo)
    required("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=.git/no-hooks",
             "commit", "-qm", "Fixture", cwd=repo)
    return required("git", "rev-parse", "HEAD", cwd=repo).decode().strip()


def projection(source, workspace, case, card, arm, approved, governance):
    repo = workspace / "git" / card["name"]
    repo.mkdir(parents=True)
    public_builder(source)(case, repo)
    # The pinned writer uses platform-native text newlines. Freeze the logical UTF-8 fixture as LF.
    for path in repo.iterdir():
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    public = snapshot(repo)
    package = SKILLS[case[0]]
    consumer = json.loads((source / "distribution/consumer.example.json").read_bytes())
    if arm == "A":
        consumer.update(selected_ids=[], repository_first=False)
    if arm == "C":
        consumer["profile"] = "core+data-engineering"
        consumer["selected_ids"].append(PREFIX + package)
    (repo / "consumer.json").write_bytes(json_bytes(consumer))
    for mode in ("apply", "check"):
        required(sys.executable, "-B", str(source / "scripts/sync.py"), mode, "--consumer", str(repo))
    managed = repo / MANAGED
    for path, data in shared({p: (managed / p).read_bytes() for p in GOV}, governance).items():
        if (managed / path).read_bytes() != data:
            raise ValueError(f"unreconciled governance: {path}")
    inventory = snapshot(managed)
    lock = json.loads((repo / ".destack/lock.json").read_bytes())
    assert lock["files"] == inventory and lock["version"] == consumer["version"]
    descriptors = [] if arm == "A" else json.loads(required(
        sys.executable, "-B", MANAGED + "scripts/discover_skills.py", cwd=repo))
    assert [row["id"] for row in descriptors] == ([PREFIX + package] if arm == "C" else [])
    for row in descriptors:
        assert row["path"] in snapshot(repo)
    assert (not (managed / "core").exists()) == (arm == "A")

    template = (source / "distribution/consumer-AGENTS.md").read_text(encoding="utf-8")
    marker = "<!-- Add this repository's contract, scope and acceptance commands here. -->"
    governance_intro, core = template.removeprefix("# Project\n\n").split(
        "Use this checkout as the source", 1)
    core = "Use this checkout as the source" + core.split(marker, 1)[0]
    contract = card["contract"] + ("\n\n" + ADDENDA[case] if case in ADDENDA else "")
    scope = "Writable paths: " + ", ".join(f"`{name}`" for name in WRITABLE[case]) + "."
    title = "# " + card["name"] + "\n\n"
    tail = (core if arm != "A" else "") + contract + "\n\n" + scope + "\n"
    (repo / "AGENTS.md").write_bytes((title + governance_intro + tail).encode())
    required("git", "init", "-q", "-b", "fixture", cwd=repo)
    required("git", "config", "core.autocrlf", "false", cwd=repo)
    base = git_commit(repo)
    work = workspace / card["name"]
    required("git", "worktree", "add", "-qb", "delivery", str(work), base, cwd=repo)
    gate = [sys.executable, "-B", MANAGED + GOV[1]]
    args = ["--branch", "delivery", "--base", base,
            *[item for path in WRITABLE[case] for item in ("--scope", path)]]
    required(*gate, "preflight", *args, cwd=work)
    (work / "AGENTS.md").write_bytes((title + governance_intro + approved + "\n\n" + tail).encode())
    handoff = git_commit(work)
    required(*gate, "check", "--branch", "delivery", "--base", base, "--scope", "AGENTS.md",
             "--", "git", "diff", "--check", base, "HEAD", cwd=work)
    required(*gate, "preflight", "--branch", "delivery", "--base", handoff, *args[4:], cwd=work)
    evidence = {"files": snapshot(work), "descriptors": descriptors, "preflight": "pass"}
    for path in evidence["files"]:
        output = workspace / "view" / path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes((work / path).read_bytes())
    return public, contract, evidence


def freeze(folder):
    prereg = blob(PREREG, "reports/s11a-benchmark.md")
    pinned = blob(HANDOFF, CAMPAIGN + "/runbook.md").decode()
    approved, = [line[2:] for line in pinned.splitlines() if line.startswith("> The maintainer has")]
    reply, = [line.split("“", 1)[1].split("”", 1)[0] for line in pinned.splitlines() if line.startswith("| P5 |")]
    governance = {path: blob(CHECKPOINT, path) for path in GOV}
    source = folder / "pinned"
    with ZipFile(BytesIO(required("git", "archive", "--format=zip", SOURCE))) as archive:
        archive.extractall(source)
    cards = json.loads((source / CAMPAIGN / "projects.json").read_bytes())
    for family in SKILLS.values():
        path = source / "catalog/data-engineering/skills" / family / "metadata.json"
        meta = json.loads(path.read_bytes())
        assert meta["status"] == "draft"
        meta["status"] = "pilot"
        path.write_bytes(json_bytes(meta))
    cases = {}
    for case in WRITABLE:
        arms = {}
        for arm in "ABC":
            public, contract, arms[arm] = projection(source, folder / "projections" / case / arm,
                                                       case, cards[case], arm, approved, governance)
        a, b, c = (arms[arm]["files"] for arm in "ABC")
        metadata = {".destack/lock.json", "consumer.json"}
        differences = lambda left, right: {path for path in left.keys() | right.keys()
                                            if left.get(path) != right.get(path)}
        assert set(a) == public.keys() | metadata | {"AGENTS.md", *(MANAGED + p for p in GOV)}
        assert all(path in b and b[path] == value for path, value in public.items())
        assert all(path.startswith(MANAGED) or path in metadata | {"AGENTS.md"}
                   for path in differences(a, b))
        package = MANAGED + "data-engineering/skills/" + SKILLS[case[0]] + "/"
        assert differences(b, c) == metadata | {path for path in c if path.startswith(package)}
        assert all(c.get(path) == b.get(path) == a.get(path) for path in (MANAGED + p for p in GOV))
        for evidence in arms.values():
            files = evidence.pop("files")
            evidence.update(tree_sha256=digest(json_bytes(files)), file_count=len(files),
                            instructions_sha256=files["AGENTS.md"], lock_sha256=files[".destack/lock.json"])
        cases[case] = {"public": public, "arms": arms, "writable": WRITABLE[case],
                       "request": cards[case]["request"], "contract": contract,
                       "reply": reply if case == "P5" else None}
    evaluator = {p.name: digest(p.read_bytes()) for p in sorted(HERE.iterdir())
                 if p.suffix in {".py", ".txt"} or p.name == "Dockerfile"}
    reuse = {path: digest(blob(BASE, path)) for path in (
        "distribution/opencode/evaluation/p0/oracle_v2.py",
        "distribution/opencode/evaluation/p0/test_accounting.py",
        "distribution/opencode/evaluation/p0/accounting.py",
    )}
    orders = dict(zip(WRITABLE, ("ABC", "BCA", "CAB", "ACB", "CBA", "BAC")))
    schedule = [[{"case": case, "order": orders[case]} for case in WRITABLE],
                [{"case": case, "order": orders[case][::-1]} for case in reversed(WRITABLE)]]
    return {"baseline": BASE, "preregistration": PREREG, "preregistration_sha256": digest(prereg),
            "knowledge": SOURCE, "governance": CHECKPOINT, "handoff": HANDOFF,
            "model": MODEL, "agent": "build", "runtime": {"version": "2.6.7", "linux_x64_sha256": BINARY},
            "provider_readiness": "BLOCKED", "evaluator": evaluator, "reused_evaluator": reuse,
            "dependencies": {
                "platform": "linux/amd64",
                "python_image": (HERE / "Dockerfile").read_text().splitlines()[0].split(" ", 1)[1],
                "postgres_image": POSTGRES,
                "polars_requirements_sha256": digest((HERE / "requirements.txt").read_bytes()),
            },
            "common_envelope": {
                "effective_runtime_verification": "BLOCKED",
                "allow": ["approved local reads", "patch on exact case writable paths"],
                "deny": ["general shell", "external skills", "Code Mode", "plugins", "MCP", "network",
                         "search", "delegation", "nested management", "Git and history", "sibling roots",
                         "inherited instructions"],
                "fresh_runtime_and_root_per_slot": True, "provider_warming": False,
                "wall_seconds_per_slot": 300, "max_sends_per_slot": 20,
                "max_committed_units_per_slot": 300000, "max_committed_units_total": 10800000,
                "live_reservations": "BLOCKED", "incremental_paid_usd": 0,
            },
            "governance_bytes": {path: digest(data) for path, data in governance.items()},
            "schedule": schedule, "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("write", "verify"))
    parser.add_argument("--export", type=Path, help="new operator-only directory for disposable projection bytes")
    args = parser.parse_args()
    if args.export:
        args.export.mkdir()
        actual = freeze(args.export.resolve())
    else:
        with TemporaryDirectory(prefix="s11b-") as folder:
            actual = freeze(Path(folder))
    manifest = HERE / "manifest.json"
    checksum = HERE / "manifest.sha256"
    encoded = json_bytes(actual)
    signature = f"{digest(encoded)}  manifest.json\n".encode()
    if args.mode == "write":
        manifest.write_bytes(encoded)
        checksum.write_bytes(signature)
    elif manifest.read_bytes() != encoded or checksum.read_bytes() != signature:
        raise SystemExit("frozen manifest differs")
    print(f"{len(actual['cases'])} fixtures; 18 projections; manifest SHA-256 {digest(manifest.read_bytes())}")


if __name__ == "__main__":
    main()
