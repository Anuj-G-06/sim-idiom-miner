"""Run SIM's repository experiments: select, collect, scan, report, or all.

Run from the repository root with ``uv run python -m analysis_experiments.run``.
All generated data stays under a named output root. No model API is called.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from .common import (
    hash_json,
    now_utc,
    read_json,
    read_jsonl,
    write_csv,
    write_json,
    write_text,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path(__file__).with_name("config.json")
DEFAULT_OUTPUT_BASE = "data/processed/analysis_experiments"


def _path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def _timestamp_name() -> str:
    """Include the local offset so repeated DST clock hours stay unambiguous."""
    return datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d_%H-%M-%S_%f%z")


def _latest_output(base: Path, *, demo: bool = False) -> Path:
    pointer = base / ("latest_demo.json" if demo else "latest.json")
    if pointer.exists():
        saved = read_json(pointer)
        if saved.get("schema_version") != 1 or not saved.get("output_root"):
            raise ValueError(f"Invalid experiment pointer: {pointer}")
        output = Path(saved["output_root"])
        output = output.resolve() if output.is_absolute() else (base / output).resolve()
        if not (output / "experiment_config.json").is_file():
            raise ValueError(
                f"Latest experiment is missing its saved configuration: {output}; "
                "choose an existing run with --output-root"
            )
        return output
    # Existing experiments predate timestamped directories and remain usable.
    legacy = base / ("demo" if demo else "main")
    if (legacy / "experiment_config.json").is_file():
        return legacy.resolve()
    raise ValueError(
        f"No existing {'demo' if demo else 'analysis'} experiment in {base}; "
        "start a new run or supply --output-root"
    )


def _output_directory(args: argparse.Namespace, config: dict, *, demo=False) -> Path:
    """New experiment commands get new roots; subsequent phases reuse one root."""
    base = _path(config.get("output_base") or DEFAULT_OUTPUT_BASE)
    args._output_base = base
    args._new_timestamped_run = False
    if args.output_root:
        output = _path(args.output_root)
    elif config.get("output_root") and not demo:
        output = _path(config["output_root"])
    elif args.resume or args.stage in {"collect", "scan", "report"}:
        output = _latest_output(base, demo=demo)
    else:
        name = ("demo_" if demo else "") + _timestamp_name()
        output = base / name
        suffix = 0
        while output.exists():
            suffix += 1
            output = base / f"{name}-{suffix:02d}"
        args._new_timestamped_run = True
    if args.resume and not (output / "experiment_config.json").is_file():
        raise ValueError(f"Cannot resume a run without saved configuration: {output}")
    return output


def _reserve_output(args: argparse.Namespace, output: Path) -> Path:
    """Atomically reserve a fresh directory, including simultaneous launches."""
    if not args._new_timestamped_run:
        output.mkdir(parents=True, exist_ok=True)
        return output
    name, suffix = output.name, 0
    while True:
        candidate = output if suffix == 0 else output.with_name(f"{name}-{suffix:02d}")
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            suffix += 1


def _remember_output(base: Path, output: Path, *, demo=False) -> None:
    try:
        value = str(output.relative_to(base))
    except ValueError:
        value = str(output)
    write_json(
        base / ("latest_demo.json" if demo else "latest.json"),
        {"schema_version": 1, "output_root": value, "updated_at": now_utc()},
    )


def load_config(args: argparse.Namespace) -> dict:
    config = read_json(_path(args.config) if args.config else DEFAULT_CONFIG)
    output = _output_directory(args, config)
    config["output_root"] = str(output)
    archive = output / "experiment_config.json"
    # Resume stages use the settings archived for this experiment rather
    # than silently reverting a pilot to the 50-repository defaults.
    if not args.config and archive.exists():
        config = read_json(archive)
        config["output_root"] = str(output)
    config = copy.deepcopy(config)
    config["output_base"] = str(args._output_base)
    for field in (
        "candidates",
        "cache",
        "rules_root",
        "repo_count",
        "seed",
        "runs",
        "latest_version",
        "overlap_threshold",
    ):
        value = getattr(args, field, None)
        if value is not None:
            config[field] = value
    if args.rule_versions is not None:
        config["rule_versions"] = args.rule_versions
    for field in ("include_tests", "include_vendored", "include_generated"):
        if getattr(args, field):
            config[field] = True
    history = config.setdefault("history", {})
    if args.no_history:
        history["enabled"] = False
    for arg, field in (
        ("history_start", "start"),
        ("history_end", "end"),
        ("history_repos", "repo_count"),
        ("interval_months", "interval_months"),
    ):
        if getattr(args, arg) is not None:
            history[field] = getattr(args, arg)
    if history.get("enabled") and history.get("end") is None:
        archived_end = (
            read_json(archive).get("history", {}).get("end")
            if archive.exists()
            else None
        )
        history["end"] = archived_end or now_utc()[:10]
    for field in (
        "candidates",
        "output_root",
        "output_base",
        "cache",
        "rules_root",
        "generation_logs",
    ):
        if config.get(field):
            config[field] = str(_path(config[field]))
    if config.get("schema_version") != 1:
        raise ValueError("Unsupported experiment configuration schema")
    if config["repo_count"] < 1:
        raise ValueError("repo_count must be positive")
    if config["latest_version"] not in config["rule_versions"]:
        raise ValueError("latest_version must be included in rule_versions")
    if not 0 < config["overlap_threshold"] <= 1:
        raise ValueError("overlap_threshold must be in (0, 1]")
    if history.get("enabled"):
        if not history.get("start") or not history.get("end"):
            raise ValueError("History requires start and end dates")
        if history.get("repo_count", 10) < 1:
            raise ValueError(
                "history.repo_count must be positive when history is enabled"
            )
    return config


def _record(output: Path, stage: str, config: dict, details: dict) -> None:
    path = output / "stages.json"
    stages = read_json(path) if path.exists() else {"schema_version": 1, "stages": {}}
    stages["stages"][stage] = dict(
        completed_at=now_utc(), config_sha256=hash_json(config), **details
    )
    write_json(path, stages)


def select(config: dict) -> list[dict]:
    from .selection import select_repositories

    output = Path(config["output_root"])
    rows = select_repositories(
        Path(config["candidates"]), output, config["repo_count"], config["seed"]
    )
    write_json(output / "experiment_config.json", config)
    _record(output, "select", config, {"repository_count": len(rows)})
    print(
        f"Selected {len(rows)} repositories: {output / 'repos_selected.csv'}",
        flush=True,
    )
    return rows


def collect(config: dict, *, allow_network: bool = True) -> list[dict]:
    from .snapshots import collect_snapshots

    output = Path(config["output_root"])
    selected_path = output / "repos_selected.jsonl"
    if not selected_path.exists():
        raise ValueError("Run the select stage first")
    selected = read_jsonl(selected_path)
    if len(selected) != config["repo_count"]:
        raise ValueError(
            "Selected repository count disagrees with config; use a new output root"
        )
    history = config.get("history", {})
    enabled = history.get("enabled", False)
    print(
        f"Collecting pinned code for {len(selected)} repos; history={'enabled' if enabled else 'disabled'}",
        flush=True,
    )
    snapshots = collect_snapshots(
        selected,
        output,
        Path(config["cache"]),
        history_start=history.get("start") if enabled else None,
        history_end=history.get("end") if enabled else None,
        interval_months=history.get("interval_months", 6),
        history_repos=history.get("repo_count", 10) if enabled else 0,
        include_tests=config.get("include_tests", False),
        include_vendored=config.get("include_vendored", False),
        include_generated=config.get("include_generated", False),
        allow_network=allow_network,
    )
    write_csv(output / "snapshots.csv", snapshots)
    write_json(output / "experiment_config.json", config)
    _record(
        output,
        "collect",
        config,
        {
            "snapshot_count": len(snapshots),
            "available_snapshot_count": sum(s["status"] == "ok" for s in snapshots),
        },
    )
    print(
        f"Collected {len(snapshots)} snapshot records: {output / 'snapshots.csv'}",
        flush=True,
    )
    return snapshots


def inventory(config: dict) -> list[dict]:
    from .scanner import discover_rulesets

    output = Path(config["output_root"])
    rulesets = discover_rulesets(
        Path(config["rules_root"]),
        config.get("runs"),
        config["rule_versions"],
        ROOT / "dataset/python/idioms",
    )
    # A preflight must not replace the registry referenced by an existing
    # scan index. The scanner publishes its matching registry on success.
    write_json(
        output / "inventory_rulesets.json", {"schema_version": 1, "rulesets": rulesets}
    )
    rows = [
        {
            "run_id": rs["run_id"],
            "model_id": rs["model_id"],
            "python_version": rs["python_version"],
            "ruleset_id": rs["ruleset_id"],
            "rule_id": rule["rule_id"],
            "idiom_id": rule["idiom_id"],
            "pep": rule["pep"],
            "valid": rule["valid"],
            "error": rule["error"],
            "config_hash": rule.get("config_hash", rule.get("config_digest")),
            "metadata_hash": rule.get("metadata_hash", rule.get("metadata_digest")),
            "modern_from": rule.get("modern_from"),
            "legacy_from": rule.get("legacy_from"),
            "structural_complexity": rule["structural_complexity"],
        }
        for rs in rulesets
        for rule in rs["rules"]
    ]
    write_csv(output / "rules_inventory.csv", rows)
    write_json(output / "experiment_config.json", config)
    _record(
        output,
        "inventory",
        config,
        {
            "ruleset_count": len(rulesets),
            "rule_count": len(rows),
            "invalid_rules": sum(not row["valid"] for row in rows),
        },
    )
    print(
        f"Inventoried {len(rulesets)} rule sets, {len(rows)} rules, {sum(not row['valid'] for row in rows)} invalid: {output / 'rules_inventory.csv'}",
        flush=True,
    )
    return rulesets


def scan(config: dict) -> dict:
    from .scanner import scan_snapshots

    output = Path(config["output_root"])
    if (
        not (output / "snapshots.jsonl").exists()
        or not (output / "files.jsonl").exists()
    ):
        raise ValueError("Run the collect stage before scanning")
    rulesets = inventory(config)
    snapshots, files = read_jsonl(output / "snapshots.jsonl"), read_jsonl(
        output / "files.jsonl"
    )
    result = scan_snapshots(
        rulesets, snapshots, files, output, latest_version=config["latest_version"]
    )
    _record(output, "scan", config, {"job_count": len(result["jobs"])})
    print(f"Scan index: {output / 'scan_index.json'}", flush=True)
    return result


def report(config: dict, *, experiments: list[str] | None = None) -> dict:
    from .export import export_occurrences
    from .reports import generate_reports

    output = Path(config["output_root"])
    if not (output / "scan_index.json").exists():
        raise ValueError("Run the scan stage before reporting")
    result = generate_reports(
        output,
        latest_version=config["latest_version"],
        overlap_threshold=config["overlap_threshold"],
        taxonomy_path=ROOT / "dataset/python/idioms",
        releases_path=ROOT / "data/external/python_releases.json",
        generation_logs=(
            Path(config["generation_logs"]) if config.get("generation_logs") else None
        ),
        experiments=experiments,
    )
    result["occurrences_export"] = export_occurrences(output)
    write_json(output / "reports/index.json", result)
    _report_page(output, result)
    _record(output, "report", config, {"report_root": str(output / "reports")})
    print(f"CSV tables and SVG plots: {output / 'reports'}", flush=True)
    return result


def _report_page(output: Path, summary: dict) -> None:
    """A local entry page makes all generated figures and tables discoverable."""
    reports = output / "reports"
    title = "SIM repository occurrence experiments"
    counts = summary.get("counts", {})
    demonstration = (output / "demo_inputs.json").exists()
    body = [
        "<!doctype html><html lang='en'><meta charset='utf-8'>",
        f"<title>{title}</title>",
        "<style>body{font:16px system-ui;max-width:1350px;margin:32px auto;padding:0 24px;color:#203040}img{display:block;max-width:100%;height:auto;border:1px solid #ddd;margin:18px 0}a{color:#075b94}li{margin:6px 0}</style>",
        f"<h1>{title}</h1>",
        (
            "<p><strong>Offline demonstration data; these are not real-repository findings.</strong></p>"
            if demonstration
            else ""
        ),
        f"<p>{counts.get('selected_repositories', 0)} repositories; {counts.get('rulesets', 0)} rule sets; {counts.get('scan_jobs', 0)} scan jobs. Latest rule snapshot: {escape(str(summary.get('latest_version', '')))}.</p>",
        "<p>Occurrence spans are exact-deduplicated within each idiom. Overlap figures use one-to-one matching. Inspect coverage and error tables alongside detections.</p>",
        "<p><a href='index.json'>Report manifest and interpretation policies</a> · <a href='../repos_selected.csv'>Repository selection</a> · <a href='../rules_inventory.csv'>Rule inventory</a> · <a href='../occurrences.csv.gz'>All occurrence spans (compressed CSV)</a></p>",
    ]
    for scope in summary.get("experiments", []):
        body.append(f"<h2>{escape(scope.title())}</h2><ul>")
        paths = [
            Path(name)
            for name in summary.get("artifacts", [])
            if Path(name).parts[:2] == ("reports", scope)
        ]
        for path in paths:
            relative = path.relative_to("reports").as_posix()
            if path.suffix == ".csv":
                body.append(
                    f"<li><a href='{escape(relative, quote=True)}'>{escape(path.name)}</a></li>"
                )
        body.append("</ul>")
        for path in paths:
            if path.suffix == ".svg":
                relative = path.relative_to("reports").as_posix()
                body.append(
                    f"<a href='{escape(relative, quote=True)}'><img loading='lazy' src='{escape(relative, quote=True)}' alt='{escape(path.stem, quote=True)}'></a>"
                )
    body.append("</html>")
    write_text(reports / "index.html", "\n".join(body))


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "stage",
        choices=["select", "collect", "inventory", "scan", "report", "all", "demo"],
    )
    ap.add_argument(
        "--config", help="JSON configuration; paths are relative to the SIM repo root"
    )
    ap.add_argument(
        "--output-root", help="explicit experiment directory to create or resume"
    )
    ap.add_argument(
        "--resume",
        action="store_true",
        help="reuse the latest experiment instead of creating a timestamped run",
    )
    ap.add_argument("--candidates")
    ap.add_argument("--cache")
    ap.add_argument("--rules-root")
    ap.add_argument("--repo-count", type=int)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--runs", nargs="+")
    ap.add_argument("--rule-versions", nargs="+")
    ap.add_argument("--latest-version")
    ap.add_argument("--overlap-threshold", type=float)
    ap.add_argument(
        "--experiments",
        nargs="+",
        choices=["models", "versions", "repositories", "history", "quality"],
        help="report only these experiments; default: all",
    )
    ap.add_argument("--no-history", action="store_true")
    ap.add_argument("--history-start")
    ap.add_argument("--history-end")
    ap.add_argument("--history-repos", type=int)
    ap.add_argument("--interval-months", type=int)
    ap.add_argument("--include-tests", action="store_true")
    ap.add_argument("--include-vendored", action="store_true")
    ap.add_argument("--include-generated", action="store_true")
    ap.add_argument(
        "--no-network",
        action="store_true",
        help="require existing git clones; never start network acquisition",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.stage == "demo":
            from .demo import prepare_demo, run_demo

            routing = read_json(_path(args.config) if args.config else DEFAULT_CONFIG)
            output = _reserve_output(args, _output_directory(args, routing, demo=True))
            print(f"Experiment directory: {output}", flush=True)
            config = prepare_demo(output)
            write_json(output / "experiment_config.json", config)
            _remember_output(args._output_base, output, demo=True)
            run_demo(output)
            return 0
        config = load_config(args)
        output = _reserve_output(args, Path(config["output_root"]))
        config["output_root"] = str(output)
        # Save routing/config before any long phase, so interruptions can resume.
        if not (output / "experiment_config.json").exists():
            write_json(output / "experiment_config.json", config)
        _remember_output(args._output_base, output)
        print(f"Experiment directory: {output}", flush=True)
        stages = (
            ["select", "collect", "scan", "report"]
            if args.stage == "all"
            else [args.stage]
        )
        for stage in stages:
            if stage == "collect":
                collect(config, allow_network=not args.no_network)
            elif stage == "report":
                report(config, experiments=args.experiments)
            else:
                globals()[stage](config)
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Experiment stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
