"""Run the authored draft through the real distributor and a public SQLite sample."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from verify import execute

SKILL = Path("data-engineering/skills/sql-reconciliation")
SKILL_ID = "data-engineering.skill.sql-reconciliation"
SQL = Path("references/reconcile.sql")


def smoke(repo):
    with tempfile.TemporaryDirectory() as temporary:
        source, consumer = (Path(temporary) / name for name in ("source", "consumer"))
        source.mkdir()
        consumer.mkdir()
        for name in ("catalog", "controls", "scripts", "docs", "references"):
            shutil.copytree(repo / name, source / name)
        shutil.copyfile(repo / "VERSION", source / "VERSION")
        metadata = source / "catalog" / SKILL / "metadata.json"
        node = json.loads(metadata.read_bytes())
        if node["id"] != SKILL_ID or node["status"] != "draft":
            raise ValueError("expected the draft reconciliation package")
        node["status"] = "pilot"  # Opt-in for this disposable consumer only.
        metadata.write_text(json.dumps(node), encoding="utf-8")
        manifest = json.loads((repo / "distribution/consumer.example.json").read_bytes())
        manifest["profile"] = "core+data-engineering"
        manifest["selected_ids"].append(SKILL_ID)
        (consumer / "consumer.json").write_text(json.dumps(manifest), encoding="utf-8")

        def call(cwd, *args):
            result = subprocess.run([sys.executable, "-B", *args], cwd=cwd, capture_output=True,
                                    encoding="utf-8", timeout=45)
            if result.returncode:
                raise ValueError(f"{' '.join(args[:2])} failed: {result.stdout}{result.stderr}")
            return result.stdout

        for operation in ("apply", "check"):
            call(source, "scripts/sync.py", operation, "--consumer", str(consumer))
        descriptors = json.loads(call(consumer, ".destack/managed/scripts/discover_skills.py"))
        descriptor, = descriptors
        if descriptor["id"] != SKILL_ID:
            raise ValueError("expected the draft descriptor in the temporary consumer")
        projected = (consumer / descriptor["path"]).parent / SQL
        content = projected.read_bytes()
        if content != (repo / "catalog" / SKILL / SQL).read_bytes():
            raise ValueError("projected resource differs from authored bytes")
        checksum = sha256(content).hexdigest()
        lock = json.loads((consumer / ".destack/lock.json").read_bytes())
        if lock["files"][(SKILL / SQL).as_posix()] != checksum:
            raise ValueError("projected resource hash missing from lock")
        sample = json.loads((repo / "sample.json").read_bytes())
        rows = execute(content.decode(), (repo / "schema.sql").read_text(encoding="utf-8"),
                       sample["scope"], sample["tables"], sample["columns"])
        if sorted(map(repr, rows)) != sorted(map(repr, map(tuple, sample["diagnostics"]))):
            raise ValueError("projected query did not match the public sample")
        return {"descriptor": descriptor, "resourceSha256": checksum, "sampleRows": rows}


if __name__ == "__main__":
    print(json.dumps(smoke(Path.cwd()), indent=2))
