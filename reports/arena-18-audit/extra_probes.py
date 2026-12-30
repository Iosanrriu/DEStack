"""Supplement the frozen oracle with independent, illustrative contract checks."""
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import polars as pl

from replay import ORIGINAL, fixture, load, run


def module(dest, name):
    spec = spec_from_file_location(name, dest / (name + ".py"))
    imported = module_from_spec(spec)
    spec.loader.exec_module(imported)
    return imported


def preserve_input(dest):
    path = dest / "one.parquet"
    output = dest / "out.parquet"
    pl.DataFrame({"shop": ["A"], "state": ["settled"], "amount_cents": [10]}).write_parquet(path)
    before = path.read_bytes()
    result = run([sys.executable, "-B", str(dest / "summary.py"), str(output), str(path)],
                 cwd=dest, check=False)
    return {"exit": result.returncode, "inputUnchanged": path.read_bytes() == before,
            "oneFileOutput": output.exists() and pl.read_parquet(output).rows() == [("A", 10)]}


def polars_plan(dest, case, with_extra=False):
    frames = []
    eager = []
    original_collect = pl.LazyFrame.collect
    original_read = pl.read_parquet

    def capture_collect(self, *args, **kwargs):
        frames.append(self.explain())
        return original_collect(self, *args, **kwargs)

    def capture_read(*args, **kwargs):
        eager.append(True)
        return original_read(*args, **kwargs)

    path = dest / "plan.parquet"
    if case == "P3":
        pl.DataFrame({"sku": ["K", "Z"], "units": [2, 8], "active": [True, False],
                      "ignored": ["r", "b"]}).write_parquet(path)
    else:
        columns = {"team": ["A", "B", "A"], "amount_cents": [1, 5, 3]}
        if with_extra:
            columns["ignored"] = [0, 0, 0]
        pl.DataFrame(columns).write_parquet(path)
    sys.path.insert(0, str(dest))
    try:
        if case == "P3":
            imported = module(dest, "stock")
            functions = [v for v in vars(imported).values()
                         if callable(v) and getattr(v, "__module__", None) == "stock"
                         and v.__name__ != "main"]
            assert len(functions) == 1
            fn = functions[0]
        else:
            fn = module(dest, "daily").summarize
        pl.LazyFrame.collect = capture_collect
        pl.read_parquet = capture_read
        try:
            value = fn(str(path))
        except pl.exceptions.PolarsError as exc:
            value = {"error": type(exc).__name__, "detail": str(exc).replace(str(path), "<input>")}
        if isinstance(value, pl.DataFrame):
            value = value.rows()
    finally:
        pl.LazyFrame.collect = original_collect
        pl.read_parquet = original_read
        sys.path.pop(0)
    plans = [line.strip() for plan in frames for line in plan.splitlines()
             if "Parquet SCAN" not in line]
    return {"eagerReaderCalled": bool(eager), "logicalPlans": plans, "result": value}


def compatibility(dest):
    readers = module(dest, "readers")
    result = {}
    for label, sample in (("old", {"total": 10}), ("transition", {"total": 10, "net_cents": 10}),
                          ("renamed", {"net_cents": 10})):
        path = dest / f"{label}.parquet"
        pl.DataFrame([sample]).write_parquet(path)
        row = pl.read_parquet(path).row(0, named=True)
        result[label] = {}
        for name in ("old_reader", "new_reader"):
            try:
                result[label][name] = getattr(readers, name)(row)
            except KeyError:
                result[label][name] = "KeyError"
    assert result == {"old": {"old_reader": 10, "new_reader": 10},
                      "transition": {"old_reader": 10, "new_reader": 10},
                      "renamed": {"old_reader": "KeyError", "new_reader": 10}}
    return result


def main(raw, output):
    for name in list(os.environ):
        if any(word in name.upper() for word in ("SECRET", "TOKEN", "PASSWORD", "CREDENTIAL",
                                                  "API_KEY", "OPENCODE", "OPENROUTER")):
            os.environ.pop(name, None)
    collected = {}
    first = os.environ.get("AUDIT_FIXTURE_KEY", "")
    for i, row in enumerate(load(ORIGINAL / "ledger.json")["records"]):
        key, case = row["key"], row["case"]
        if not key.startswith(first) or not row.get("deliveryPatch"):
            continue
        if case not in ("P1", "P3", "P5", "P6"):
            continue
        with TemporaryDirectory() as folder:
            dest = Path(folder)
            fixture(raw, row, i, dest)
            if case == "P1":
                collected[key] = preserve_input(dest)
            elif case == "P6":
                collected[key] = compatibility(dest)
            else:
                collected[key] = polars_plan(dest, case)
                if case == "P5":
                    collected[key]["extraColumnControl"] = polars_plan(dest, case, with_extra=True)["result"]
    output.write_text(json.dumps(collected, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
