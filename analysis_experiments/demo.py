"""Offline end-to-end example using tiny, locally generated git histories."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .common import read_json, write_json, write_jsonl


def _git(path: Path, *args: str, date: str | None = None) -> str:
    environment = dict(
        os.environ,
        GIT_AUTHOR_NAME="SIM demo",
        GIT_AUTHOR_EMAIL="sim-demo@example.invalid",
        GIT_COMMITTER_NAME="SIM demo",
        GIT_COMMITTER_EMAIL="sim-demo@example.invalid",
        GIT_CONFIG_NOSYSTEM="1",
    )
    if date:
        environment.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    result = subprocess.run(
        ["git", "-C", str(path), "-c", "commit.gpgsign=false", *args],
        capture_output=True,
        text=True,
        env=environment,
        timeout=30,
    )
    if result.returncode:
        raise RuntimeError(f"Demo git command failed: {result.stderr}")
    return result.stdout.strip()


def prepare_demo(output: Path) -> dict:
    """Create self-contained sample inputs without contacting GitHub or an LLM."""
    output = Path(output).resolve()
    manifest = output / "demo_inputs.json"
    if manifest.exists():
        return read_json(manifest)
    if (output / "repos_selected.jsonl").exists():
        raise ValueError(
            "Demo needs its own output root; this root contains a real selection"
        )
    base = output / "demo_inputs"
    base.mkdir(parents=True, exist_ok=True)
    candidates = []
    for i, stars in enumerate((750, 1700, 5000, 20000)):
        repo = base / "repositories" / f"sample-{i}"
        repo.mkdir(parents=True, exist_ok=True)
        if not (repo / ".git").exists():
            _git(repo, "init", "--quiet", "--initial-branch=main")
            (repo / "pyproject.toml").write_text(
                '[project]\nname="sim-demo"\nversion="0.1"\nrequires-python=">=3.6"\n'
            )
            (repo / "module.py").write_text("value = 1000\n")
            (repo / "later_deleted.py").write_text('label = f"value={1000}"\n')
            _git(repo, "add", ".")
            _git(
                repo,
                "commit",
                "--quiet",
                "-m",
                "initial source",
                date="2017-01-01T12:00:00Z",
            )
            (repo / "module.py").write_text(
                f'value = {i + 1}_000\nlabel = f"value={{value}}"\n'
            )
            _git(repo, "add", ".")
            _git(
                repo,
                "commit",
                "--quiet",
                "-m",
                "introduce numeric separators",
                date="2020-01-01T12:00:00Z",
            )
            _git(repo, "rm", "--quiet", "later_deleted.py")
            (repo / "pyproject.toml").write_text(
                '[project]\nname="sim-demo"\nversion="0.2"\nrequires-python=">=3.10"\n'
            )
            (repo / "module.py").write_text(
                f'value = {i + 1}_000\nlabel = f"value={{value}}"\nplain = 42\n'
            )
            _git(repo, "add", ".")
            _git(
                repo,
                "commit",
                "--quiet",
                "-m",
                "remove file and raise support floor",
                date="2024-01-01T12:00:00Z",
            )
        candidates.append(
            {
                "full_name": f"sim-demo/sample-{i}",
                "stars": stars,
                "default_branch": "main",
                "clone_path": str(repo),
                "domain": "demo",
                "snapshot_date": "2025-01-01T00:00:00Z",
            }
        )
    candidate_path = base / "candidates.jsonl"
    write_jsonl(candidate_path, candidates)
    import yaml

    for run in ("model-a", "model-b"):
        for version in ("3.8", "3.15"):
            folder = base / "rules" / run / version
            folder.mkdir(parents=True, exist_ok=True)
            numeric = {
                "id": "numeric",
                "language": "python",
                "metadata": {
                    "idiom_id": "numeric-underscores",
                    "pep": "515",
                    "modern_from": "3.6",
                },
                "rule": {"kind": "integer"},
            }
            if run == "model-a" or version == "3.15":
                numeric["rule"]["regex"] = "_"
            (folder / "numeric.yml").write_text(
                yaml.safe_dump(numeric, sort_keys=False)
            )
            if version == "3.15":
                fstring = {
                    "id": "formatted-string",
                    "language": "python",
                    "metadata": {
                        "idiom_id": "fstring",
                        "pep": "498",
                        "modern_from": "3.6",
                    },
                    "rule": {"kind": "string", "regex": "^[fF]"},
                }
                (folder / "formatted-string.yml").write_text(
                    yaml.safe_dump(fstring, sort_keys=False)
                )
    config = {
        "schema_version": 1,
        "candidates": str(candidate_path),
        "output_root": str(output),
        "cache": str(base / "cache"),
        "repo_count": 4,
        "seed": 20260927,
        "rules_root": str(base / "rules"),
        "runs": ["model-a", "model-b"],
        "rule_versions": ["3.8", "3.15"],
        "latest_version": "3.15",
        "include_tests": False,
        "include_vendored": False,
        "include_generated": False,
        "history": {
            "enabled": True,
            "repo_count": 4,
            "start": "2016-12-31",
            "end": "2025-01-01",
            "interval_months": 24,
        },
        "overlap_threshold": 0.5,
        "generation_logs": None,
    }
    write_json(manifest, config)
    return config


def run_demo(output: Path) -> dict:
    from .run import collect, report, scan, select

    config = prepare_demo(output)
    select(config)
    collect(config, allow_network=False)
    scan(config)
    return report(config)
