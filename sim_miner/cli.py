"""One entry point for the whole pipeline.

    sim mine        stages 1-2   frame GitHub, apply the hard gates
    sim manifest    pin the frame to commit SHAs so it can be shared
    sim measure     stages 3-4   clone, read each file at each commit
    sim rank        stages 5-6   rank on the measured columns, cut to N
    sim dataset     find every occurrence, attribute it to a PEP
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


def _corpus(module: str, argv: list[str]) -> int:
    """Delegate to a corpus-stage module. Nothing is reimplemented here."""
    import importlib  # noqa: PLC0415

    return importlib.import_module("sim_miner.corpus." + module).main(argv)


def cmd_mine(a) -> int:
    return _corpus(
        "frame",
        [
            "--out",
            str(paths.CANDIDATES),
            "--funnel-out",
            str(paths.FUNNEL),
            "--per-band",
            str(a.per_band),
        ],
    )


def cmd_manifest(a) -> int:
    """Pin the frame. Cheap: one `git ls-remote` per repo, never a clone."""
    argv = ["--candidates", str(paths.CANDIDATES), "--cache", str(paths.CACHE),
            "--out", str(paths.MANIFEST)]
    return _corpus("manifest", argv)


def cmd_measure(a) -> int:
    argv = [
        "--corpus",
        str(paths.CANDIDATES),
        "--manifest",
        str(paths.MANIFEST),
        "--out",
        str(paths.FILES),
        "--repos-out",
        str(paths.REPOS),
        "--commits-out",
        str(paths.REPO_COMMITS),
        "--removals-out",
        str(paths.FILE_REMOVALS),
        "--workdir",
        str(paths.CACHE),
    ]
    if a.repos:
        argv += ["--repos", str(a.repos)]
    if a.at_head:
        argv += ["--at-head"]
    if a.resume:
        argv += ["--resume"]
    return _corpus("measure", argv)


def cmd_rank(a) -> int:
    argv = [
        "--files",
        str(paths.FILES),
        "--repos",
        str(paths.REPOS),
        "--out",
        str(paths.CORPUS),
        "--target",
        str(a.target),
    ]
    if a.peps:
        argv += ["--peps"] + [str(p) for p in a.peps]
    return _corpus("cut", argv)


def cmd_dataset(a) -> int:
    """Identification only. Pairing legacy with modern is an eval task."""
    from .benchmark import build as runner  # noqa: PLC0415

    argv = [
        "--files",
        str(paths.FILES),
        "--rules",
        str(paths.RULES),
        "--cache",
        str(paths.CACHE),
        "--out",
        str(paths.DATASET),
    ]
    if a.peps:
        argv += ["--peps"] + [str(p) for p in a.peps]
    if a.csv:
        argv += ["--csv"]
    return runner.main(argv)


def cmd_hits(a) -> int:
    """Every rule of every run over every (file, commit): counts, not spans."""
    from .benchmark import hits  # noqa: PLC0415

    argv = ["--workers", str(a.workers)] + (["--resume"] if a.resume else [])
    return hits.main(argv)


def cmd_profile(_a) -> int:
    """Per time, throughout, by month, and rule coverage; see docs/08-run-1.md."""
    from .profile import run  # noqa: PLC0415

    return run.main([])


def cmd_export(a) -> int:
    tables = a.tables or [
        str(paths.REPOS),
        str(paths.REPO_COMMITS),
        str(paths.FILES),
        str(paths.CORPUS),
    ]
    return _corpus("export", tables + ["--out-dir", str(paths.CSV)])


def cmd_all(a) -> int:
    """The whole chain. Stops at the first failure rather than carrying on."""
    for name, fn in (
        ("mine", cmd_mine),
        ("measure", cmd_measure),
        ("rank", cmd_rank),
        ("dataset", cmd_dataset),
    ):
        print("\n==> %s" % name)
        rc = fn(a)
        if rc:
            print("  %s failed (%d); stopping." % (name, rc))
            return rc
    return 0


def cmd_paths(_a) -> int:
    paths.ensure()
    rows = (
        ("external  third-party, immutable", paths.EXTERNAL),
        ("raw       pulled, unchanged", paths.RAW),
        ("interim   transformed", paths.INTERIM),
        ("processed THE DATASET", paths.PROCESSED),
        ("", None),
        ("rules     (code, not data)", paths.RULES),
        ("cache     clones, gitignored", paths.CACHE),
    )
    for label, p in rows:
        if p is None:
            print()
            continue
        n = len(list(p.glob("*"))) if p.exists() else 0
        print(
            "  %-38s %-52s %s"
            % (label, p, ("%d entries" % n) if p.exists() else "[missing]")
        )
    print("\n  SIM_DATA moves the tree; SIM_CACHE moves the clones.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="sim",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("mine", help="stages 1-2: frame + gate")
    p.add_argument("--per-band", type=int, default=110)
    p.set_defaults(fn=cmd_mine)

    p = sub.add_parser("manifest", help="pin the frame to commit SHAs")
    p.set_defaults(fn=cmd_manifest)

    p = sub.add_parser("measure", help="stages 3-4: clone + measure per commit")
    p.add_argument("--repos", type=int, default=0, help="only the first N")
    p.add_argument(
        "--at-head",
        action="store_true",
        help="read files at HEAD instead of at their own commit. "
        "Faster and wrong for any temporal question.",
    )
    p.add_argument(
        "--resume",
        action="store_true",
        help="append, skipping repositories already measured",
    )
    p.set_defaults(fn=cmd_measure)

    p = sub.add_parser("rank", help="stages 5-6: rank + cut")
    p.add_argument("--target", type=int, default=50)
    p.add_argument(
        "--peps",
        type=int,
        nargs="*",
        default=None,
        help="select the corpus FOR these PEPs",
    )
    p.set_defaults(fn=cmd_rank)

    p = sub.add_parser("dataset", help="find and attribute every occurrence")
    p.add_argument("--peps", type=int, nargs="*", default=None)
    p.add_argument("--csv", action="store_true")
    p.set_defaults(fn=cmd_dataset)

    p = sub.add_parser("hits", help="every rule of every run, counted per (file, commit)")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--resume", action="store_true")
    p.set_defaults(fn=cmd_hits)

    p = sub.add_parser("profile", help="run 1 analysis: per time, throughout, coverage")
    p.set_defaults(fn=cmd_profile)

    p = sub.add_parser("export", help="spreadsheet views")
    p.add_argument("tables", nargs="*")
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("all", help="the whole chain")
    p.add_argument("--per-band", type=int, default=110)
    p.add_argument("--repos", type=int, default=0)
    p.add_argument("--at-head", action="store_true")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--target", type=int, default=50)
    p.add_argument("--peps", type=int, nargs="*", default=None)
    p.add_argument("--csv", action="store_true")
    p.set_defaults(fn=cmd_all)

    p = sub.add_parser("paths", help="where everything reads and writes")
    p.set_defaults(fn=cmd_paths)

    args = ap.parse_args(argv)
    paths.ensure()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
