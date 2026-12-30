"""Assert rejection of a duplicate transition directly on a fresh PostgreSQL."""
import json
from pathlib import Path
import sys
import time

from replay import run


def main(raw, output):
    outcomes = {}
    for arm in ("on", "off"):
        container = f"arena-audit-m5-duplicate-{arm}"
        run(["docker", "run", "-d", "--rm", "--network", "none", "--name", container,
             "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "postgres:15"])
        try:
            for _ in range(25):
                ready = run(["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
                             "-U", "postgres"], check=False)
                if ready.returncode == 0:
                    break
                time.sleep(1)
            else:
                raise RuntimeError("PostgreSQL readiness failed")
            query = ["docker", "exec", "-i", container, "psql", "-XqAt",
                     "-v", "ON_ERROR_STOP=1", "-U", "postgres"]
            key = f"M5-gpt-{arm}"
            schema = raw / "records" / key / "artifact/schema.sql"
            run(query, input=schema.read_bytes())
            run(query, input=b"INSERT INTO delivery_status(delivery_id,transition_id,status,changed_at)"
                             b" VALUES ('D','t1','packed',10),('D','t2','sent',10);")
            rejection = run(query, check=False, input=b"\\set VERBOSITY verbose\n"
                            b"INSERT INTO delivery_status(delivery_id,transition_id,status,changed_at)"
                            b" VALUES ('D','t1','wrong',10);")
            survivors = run(query, input=b"SELECT transition_id || ':' || status"
                            b" FROM delivery_status WHERE delivery_id='D' ORDER BY transition_id;")
            observed = survivors.stdout.decode().splitlines()
            assert rejection.returncode != 0 and b"23505" in rejection.stderr
            assert observed == ["t1:packed", "t2:sent"]
            outcomes[key] = {"sqlstate": "23505", "survivors": observed}
        finally:
            run(["docker", "stop", container])
    output.write_text(json.dumps(outcomes, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
