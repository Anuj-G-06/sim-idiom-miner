"""One entry point for the whole pipeline.

    sim mine        stages 1-2   frame GitHub, apply the hard gates
    sim measure     stages 3-4   clone, read each file at each commit
    sim rank        stages 5-6   rank on the measured columns, cut to N
    sim benchmark   detect + match, in one pass
    sim export      spreadsheet views of any table
    sim all         the chain, end to end
    sim paths       where everything reads and writes

Before this there were nine separate `python -m ...` invocations, each
with its own defaults and its own idea of where output belonged. The
subcommands below delegate to those same modules -- nothing is
reimplemented here -- but they share one set of paths, so a run cannot
scatter its output across four directories again.

Every path defaults to `sim_miner.paths`; override any of them per run,
or move the whole tree with SIM_DATA.
"""
from __future__ import annotations

import argparse
import sys

from . import paths


def _miner(module: str, argv: list[str]) -> int:
    """Run a layer-1 CLI, which lives in the sim_miner package."""
    sys.path.insert(0, str(paths.REPO / "sim_miner"))
    import importlib                                              # noqa: PLC0415
    return importlib.import_module("sim_miner.corpus." + module).main(argv)


def cmd_mine(a) -> int:
    return _miner("run", ["--out", str(paths.CANDIDATES),
                          "--funnel-out", str(paths.FUNNEL),
                          "--per-band", str(a.per_band)])


def cmd_measure(a) -> int:
    argv = ["--corpus", str(paths.CANDIDATES), "--out", str(paths.FILES),
            "--repos-out", str(paths.REPOS), "--commits-out", str(paths.REPO_COMMITS),
            "--workdir", str(paths.CACHE)]
    if a.repos:
        argv += ["--repos", str(a.repos)]
    if a.at_head:
        argv += ["--at-head"]
    return _miner("build_files", argv)


def cmd_rank(a) -> int:
    argv = ["--files", str(paths.FILES), "--repos", str(paths.REPOS),
            "--out", str(paths.CORPUS), "--target", str(a.target)]
    if a.peps:
        argv += ["--peps"] + [str(p) for p in a.peps]
    return _miner("finalise", argv)


def cmd_benchmark(a) -> int:
    from .benchmark import run as runner                          # noqa: PLC0415
    argv = ["--files", str(paths.FILES), "--commits", str(paths.REPO_COMMITS),
            "--rules", str(paths.RULES), "--cache", str(paths.CACHE),
            "--out", str(paths.BENCHMARK_ROWS)]
    if a.peps:
        argv += ["--peps"] + [str(p) for p in a.peps]
    if a.instances:
        argv += ["--instances-out", str(paths.INSTANCES)]
    if a.csv:
        argv += ["--csv"]
    return runner.main(argv)


def cmd_export(a) -> int:
    tables = a.tables or [str(paths.REPOS), str(paths.REPO_COMMITS),
                          str(paths.FILES), str(paths.CORPUS)]
    return _miner("export", tables + ["--out-dir", str(paths.CSV)])


def cmd_all(a) -> int:
    """The whole chain. Stops at the first failure rather than carrying on."""
    for name, fn in (("mine", cmd_mine), ("measure", cmd_measure),
                     ("rank", cmd_rank), ("benchmark", cmd_benchmark)):
        print("\n==> %s" % name)
        rc = fn(a)
        if rc:
            print("  %s failed (%d); stopping." % (name, rc))
            return rc
    return 0


def cmd_paths(_a) -> int:
    paths.ensure()
    rows = (("external  third-party, immutable", paths.EXTERNAL),
            ("raw       pulled, unchanged", paths.RAW),
            ("interim   transformed", paths.INTERIM),
            ("processed THE DATASET", paths.PROCESSED),
            ("", None),
            ("rules     (code, not data)", paths.RULES),
            ("cache     clones, outside the repo", paths.CACHE))
    for label, p in rows:
        if p is None:
            print()
            continue
        n = len(list(p.glob("*"))) if p.exists() else 0
        print("  %-38s %-52s %s"
              % (label, p, ("%d entries" % n) if p.exists() else "[missing]"))
    print("\n  SIM_DATA moves the tree; SIM_CACHE moves the clones.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sim", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("mine", help="stages 1-2: frame + gate")
    p.add_argument("--per-band", type=int, default=110)
    p.set_defaults(fn=cmd_mine)

    p = sub.add_parser("measure", help="stages 3-4: clone + measure per commit")
    p.add_argument("--repos", type=int, default=0, help="only the first N")
    p.add_argument("--at-head", action="store_true",
                   help="read files at HEAD instead of at their own commit. "
                        "Faster and wrong for any temporal question.")
    p.set_defaults(fn=cmd_measure)

    p = sub.add_parser("rank", help="stages 5-6: rank + cut")
    p.add_argument("--target", type=int, default=50)
    p.add_argument("--peps", type=int, nargs="*", default=None,
                   help="select the corpus FOR these PEPs")
    p.set_defaults(fn=cmd_rank)

    p = sub.add_parser("benchmark", help="detect + match, one pass")
    p.add_argument("--peps", type=int, nargs="*", default=None)
    p.add_argument("--instances", action="store_true",
                   help="also write the detection-only table")
    p.add_argument("--csv", action="store_true")
    p.set_defaults(fn=cmd_benchmark)

    p = sub.add_parser("export", help="spreadsheet views")
    p.add_argument("tables", nargs="*")
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("all", help="the whole chain")
    p.add_argument("--per-band", type=int, default=110)
    p.add_argument("--repos", type=int, default=0)
    p.add_argument("--at-head", action="store_true")
    p.add_argument("--target", type=int, default=50)
    p.add_argument("--peps", type=int, nargs="*", default=None)
    p.add_argument("--instances", action="store_true")
    p.add_argument("--csv", action="store_true")
    p.set_defaults(fn=cmd_all)

    p = sub.add_parser("paths", help="where everything reads and writes")
    p.set_defaults(fn=cmd_paths)

    args = ap.parse_args(argv)
    paths.ensure()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
