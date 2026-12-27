"""Prepare disposable consumer projects using the standard distribution."""

from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys

from .artifacts import read_json, sha, write_bytes, write_json
from .contract_checks import ROOT
from .seeds import sample


MANAGED = ".destack/managed/"
MODE = MANAGED + "core/skills/destack-mode/SKILL.md"
DOMAIN = MANAGED + "data-engineering/skills/sql-business-grain-reconciliation/"
SQL_SKILL = "sql-business-grain-reconciliation"
SQL_CATALOG = "data-engineering.skill." + SQL_SKILL
REFERENCE = DOMAIN + "reference-v2.sql"
GUIDE = MANAGED + "docs/routing-guide.md"
EDITABLE = {"reconcile.sql", "review_before.json", "review_after.json"}
PROJECT_READS = {"CONTRACT.md", "STYLE.md", "schema.sql", "reconcile.sql"}
DISCOVERY = "python -B .destack/managed/scripts/discover_skills.py"
CHECK = "python -B verify.py"
FIX = MANAGED + "references/pstack/skills/principle-fix-root-causes/SKILL.md"
PROVE = MANAGED + "references/pstack/skills/principle-prove-it-works/SKILL.md"
BEHAVIOR = MANAGED + "references/pstack/skills/principle-test-behavior-not-implementation/SKILL.md"
PREFIX = MANAGED + "references/pstack/"
READABLE = PROJECT_READS | {"AGENTS.md", "verify.py", "sample.json", "consumer.json", GUIDE, FIX, PROVE,
                            BEHAVIOR, MODE, MANAGED + "core/playbooks/change-with-evidence/PLAYBOOK.md",
                            MANAGED + "core/principles/evidence-before-assertion/PRINCIPLE.md"}


def linked(path):
    details = path.lstat()
    return path.is_symlink() or bool(getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def canonical_file(project, relative):
    path = PurePosixPath(relative)
    if not relative or path.is_absolute() or ".." in path.parts or ":" in relative or "\\" in relative:
        raise ValueError("invalid projection-relative path")
    target = project
    for segment in path.parts:
        target = target / segment
        if linked(target):
            raise ValueError("link or reparse point in projected path")
    if target.resolve(strict=True).relative_to(project.resolve()).as_posix() != relative or not target.is_file():
        raise ValueError("file does not resolve to the authorized projection path")
    return target


def snapshot(project):
    import os

    result = {}
    for folder, directories, files in os.walk(project):
        if Path(folder) == project and ".git" in directories:
            directories.remove(".git")
        for name in directories + files:
            path = Path(folder) / name
            if linked(path):
                raise ValueError("link or reparse point in project")
        for name in files:
            path = Path(folder) / name
            result[path.relative_to(project).as_posix()] = sha(path.read_bytes())
    return result


def allowed_projection(project, arm):
    if arm not in {"enabled", "core", "force"}:
        raise ValueError("unknown experimental arm")
    lock_path = canonical_file(project, ".destack/lock.json")
    lock = read_json(lock_path)
    paths = {"destack-mode": MODE}
    if arm != "core":
        paths[SQL_SKILL] = DOMAIN + "SKILL.md"
    if arm == "core" and any(path.startswith(DOMAIN.removeprefix(MANAGED)) for path in lock["files"]):
        raise ValueError("core contains the domain projection")
    skills = {}
    for skill, path in paths.items():
        data = canonical_file(project, path).read_bytes()
        digest = sha(data)
        if digest != lock["files"][path.removeprefix(MANAGED)]:
            raise ValueError("projection lock and local skill bytes differ")
        skills[skill] = {"origin": path, "sourceSha256": digest, "bodySha256": sha(skill_body(data))}
    return {"manifestSha256": sha(lock_path.read_bytes()), "skills": skills}


def skill_body(data):
    """The native activation envelope omits YAML metadata and trims its body."""
    text = data.decode("utf-8").replace("\r\n", "\n")
    if text.startswith("---\n"):
        header, delimiter, body = text[4:].partition("\n---\n")
        if not delimiter or not header:
            raise ValueError("skill has malformed front matter")
        text = body
    text = text.strip()
    if not text:
        raise ValueError("skill body is empty")
    return text.encode("utf-8")


def config(extra_skill_dirs=()):
    permissions = [{"action": action, "resource": "*", "effect": "deny"} for action in
                   ("edit", "shell", "external_directory", "websearch", "webfetch", "subagent")]
    permissions.extend({"action": "edit", "resource": path, "effect": "allow"} for path in sorted(EDITABLE))
    permissions.extend({"action": "shell", "resource": command, "effect": "allow"} for command in (DISCOVERY, CHECK))
    # ID-based native policy cannot itself pin origin. Disable both native
    # activation routes; use the hash-verified local read and discovery route.
    policies = [{"action": action, "resource": resource, "effect": "deny"} for action, resource in (
        ("skill.use", "*"), ("tool.use", "skill:*"), ("tool.use", "external_directory:*"),
        ("tool.use", "subagent:*"), ("mcp.use", "*"), ("websearch.use", "*"),
        ("tool.use", "webfetch:*"), ("plugin.use", "*"),
    )]
    return {
        "skills": [MANAGED + "core/skills", DOMAIN.rstrip("/"), *extra_skill_dirs],
        "policies": policies,
        "agents": {"build": {"permissions": permissions}},
    }


def git(project, *args):
    return subprocess.check_output(["git", "-C", str(project), *args], stderr=subprocess.PIPE)


def git_state(project):
    return {"head": git(project, "rev-parse", "HEAD").decode().strip(),
            "tree": git(project, "write-tree").decode().strip(),
            "remotes": git(project, "remote").decode().splitlines(),
            "commits": int(git(project, "rev-list", "--count", "HEAD"))}


def materialize(project, arm, sql, public_sample=None, extra_skill_dirs=()):
    project.mkdir(parents=True)
    consumer = read_json(ROOT / "distribution/consumer.example.json")
    if arm != "core":
        consumer["profile"] = "core+data-engineering"
        consumer["selected_ids"].append(SQL_CATALOG)
    write_json(project / "consumer.json", consumer)
    for action in ("apply", "check"):
        subprocess.run([sys.executable, "-B", str(ROOT / "scripts/sync.py"), action, "--consumer", str(project)],
                       cwd=ROOT, capture_output=True, check=True)
    contract = Path(__file__).with_name("CONTRACT.md")
    style = Path(__file__).with_name("STYLE.md")
    for source in (contract, style, *(ROOT / "distribution/opencode/evaluation/reconciliation" / name
                                      for name in ("schema.sql", "verify.py"))):
        write_bytes(project / source.name, source.read_bytes())
    write_bytes(project / "reconcile.sql", sql)
    write_json(project / "sample.json", sample() if public_sample is None else public_sample)
    instructions = (ROOT / "distribution/consumer-AGENTS.md").read_text(encoding="utf-8")
    write_bytes(project / "AGENTS.md", (instructions + "\nFollow CONTRACT.md and STYLE.md. "
                                      "Only the three explicitly editable files are in scope.\n").encode("utf-8"))
    write_json(project / "opencode.json", config(extra_skill_dirs))
    git(project, "init", "-q")
    git(project, "-c", "core.autocrlf=false", "add", "-f", ".")
    git(project, "-c", "user.name=DEStack evaluation", "-c", "user.email=local@example.invalid",
        "-c", "core.hooksPath=.git/no-hooks", "-c", "commit.gpgsign=false", "commit", "-qm", "Initial review fixture")
    return snapshot(project), allowed_projection(project, arm), git_state(project)
