"""Pin repository code and inventory exact historical trees without checkout."""

from __future__ import annotations

import ast
import calendar
import configparser
import datetime as dt
import hashlib
import io
import os
import re
import subprocess
import sys
import tokenize
import tomllib
from pathlib import Path

from sim_miner.corpus.ci_config import ci_python_versions
from sim_miner.corpus.code_metrics import classify_path, line_metrics
from sim_miner.corpus.floor import effective_floor

from .common import hash_json, now_utc, read_json, write_json, write_jsonl
from .selection import validate_repo_name

_CLASSIFIER = re.compile(r"Programming Language :: Python :: (\d+\.\d+)")
_SHA = re.compile(r"[0-9a-f]{40,64}\Z")


def _git(
    path: Path | None, *args: str, allow_network: bool = True, data: bytes | None = None
) -> bytes:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    if not allow_network:
        env["GIT_NO_LAZY_FETCH"] = "1"
    result = subprocess.run(
        ["git", *(["-C", str(path)] if path else []), *args],
        input=data,
        capture_output=True,
        env=env,
        timeout=1800,
    )
    if result.returncode:
        raise RuntimeError(
            f"git {' '.join(args[:2])}: {result.stderr.decode('utf-8', 'replace')[:500]}"
        )
    return result.stdout


def _tree(path: Path, sha: str, allow_network: bool) -> dict[str, tuple[str, str]]:
    result = {}
    for entry in _git(
        path, "ls-tree", "-rz", "--full-tree", sha, allow_network=allow_network
    ).split(b"\0"):
        if not entry:
            continue
        header, name = entry.split(b"\t", 1)
        mode, kind, blob = header.decode("ascii").split()
        if kind == "blob" and mode in {"100644", "100755"}:
            try:
                filename = name.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError(
                    f"Non-UTF-8 Git path in {path} at {sha}: {name!r}; "
                    "snapshot inventories require UTF-8 filenames"
                ) from exc
            result[filename] = (blob, mode)
    return result


def _read_blobs(path: Path, blobs: list[str], allow_network: bool) -> dict[str, bytes]:
    """One batch object read per snapshot, with strict missing-blob checks."""
    unique = sorted(set(blobs))
    if not unique:
        return {}
    request_data = ("\n".join(unique) + "\n").encode()
    # Batch-check without lazy fetch, then request all absent blobs together.
    # Letting cat-file trigger one network fetch per blob makes large partial
    # clones orders of magnitude slower even though the read is batched.
    check = _git(
        path, "cat-file", "--batch-check", data=request_data, allow_network=False
    )
    missing = [
        line.split()[0].decode("ascii")
        for line in check.splitlines()
        if line.endswith(b" missing")
    ]
    if missing:
        if not allow_network:
            raise RuntimeError(
                f"{len(missing)} pinned blobs are absent and network access is disabled"
            )
        for offset in range(0, len(missing), 1000):
            batch = ("\n".join(missing[offset : offset + 1000]) + "\n").encode()
            _git(
                path,
                "-c",
                "fetch.negotiationAlgorithm=noop",
                "fetch",
                "--quiet",
                "--no-tags",
                "--no-write-fetch-head",
                "--recurse-submodules=no",
                "--stdin",
                "origin",
                data=batch,
            )
    raw = _git(
        path, "cat-file", "--batch", data=request_data, allow_network=allow_network
    )
    result = {}
    offset = 0
    for requested in unique:
        end = raw.find(b"\n", offset)
        if end < 0:
            raise RuntimeError("Truncated git cat-file header")
        header = raw[offset:end].decode("ascii").split()
        if len(header) != 3 or header[1] != "blob":
            raise RuntimeError(
                f"Cannot read pinned blob {requested}: {' '.join(header)}"
            )
        size = int(header[2])
        offset = end + 1
        result[requested] = raw[offset : offset + size]
        offset += size + 1
        if len(result[requested]) != size:
            raise RuntimeError(f"Truncated pinned blob {requested}")
    return result


def _text(raw: bytes) -> str:
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        return raw.decode(encoding)
    except (SyntaxError, UnicodeError, LookupError):
        return raw.decode("utf-8", "replace")


def _metadata_path(name: str) -> bool:
    return name in {
        "pyproject.toml",
        "setup.cfg",
        "setup.py",
        "tox.ini",
        ".travis.yml",
        "noxfile.py",
        ".python-version",
    } or (name.startswith(".github/workflows/") and name.endswith((".yml", ".yaml")))


def _python_floor(metadata: dict[str, str]) -> tuple[str | None, str | None]:
    """Read declared packaging support first, then classifiers, then CI.

    setup.py and noxfile.py are read as data and are never executed. Dynamic
    expressions that cannot be resolved statically remain unknown.
    """
    declarations: list[tuple[str, str]] = []
    classifier_sets: list[tuple[str, list[str]]] = []
    for name in ("pyproject.toml", "setup.cfg", "setup.py"):
        text = metadata.get(name)
        if text is None:
            continue
        classifier_sets.append((name, _CLASSIFIER.findall(text)))
        req = None
        if name == "pyproject.toml":
            try:
                value = tomllib.loads(text).get("project", {}).get("requires-python")
                req = value if isinstance(value, str) else None
            except (tomllib.TOMLDecodeError, AttributeError):
                pass
        elif name == "setup.cfg":
            config = configparser.ConfigParser(interpolation=None)
            try:
                config.read_string(text)
                req = config.get("options", "python_requires", fallback=None)
            except configparser.Error:
                pass
        else:
            try:
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, ast.keyword) and node.arg == "python_requires":
                        if isinstance(node.value, ast.Constant) and isinstance(
                            node.value.value, str
                        ):
                            req = node.value.value
                            break
            except (SyntaxError, ValueError):
                pass
        if req:
            declarations.append((name, req))
    for name, req in declarations:
        value = effective_floor(req, [])
        if value:
            return "%d.%d" % value, f"declared:{name}"
    for name, classifiers in classifier_sets:
        value = effective_floor(None, classifiers)
        if value:
            return "%d.%d" % value, f"classifiers:{name}"
    found: list[tuple[tuple[int, int], str]] = []
    for name, text in sorted(metadata.items()):
        if name in {"pyproject.toml", "setup.cfg", "setup.py"}:
            continue
        if name == ".python-version":
            versions = [
                (int(match[0]), int(match[1]))
                for match in re.findall(r"(?m)^\s*(\d+)\.(\d+)(?:\.\d+)?\s*$", text)
            ]
        else:
            versions = ci_python_versions(
                text, travis=name == ".travis.yml", tox=name == "tox.ini"
            )
        found.extend((version, name) for version in versions)
    if found:
        value, name = min(found)
        return "%d.%d" % value, f"ci:{name}"
    return None, None


def _dates(start: str | None, end: str | None, months: int) -> list[dt.date]:
    if isinstance(months, bool) or not isinstance(months, int) or months < 1:
        raise ValueError("interval_months must be positive")
    if not start and not end:
        return []
    if not start or not end:
        raise ValueError("history_start and history_end must be supplied together")
    first, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if first > last:
        raise ValueError("history_start must not be after history_end")
    result = []
    index = 0
    while True:
        absolute_month = first.year * 12 + first.month - 1 + index * months
        year, month0 = divmod(absolute_month, 12)
        day = min(first.day, calendar.monthrange(year, month0 + 1)[1])
        value = dt.date(year, month0 + 1, day)
        if value > last:
            break
        result.append(value)
        index += 1
    return result


def _repo_path(row: dict, cache: Path, allow_network: bool) -> Path:
    name = validate_repo_name(row.get("full_name") or row.get("repo"))
    if row.get("clone_path"):
        path = Path(row["clone_path"]).expanduser().resolve()
        if not path.exists():
            raise ValueError(f"{name}: local clone_path does not exist: {path}")
    else:
        path = cache / name.replace("/", "__")
        if not path.exists():
            if not allow_network:
                raise ValueError(
                    f"{name}: clone is absent and network access is disabled"
                )
            path.parent.mkdir(parents=True, exist_ok=True)
            _git(
                None,
                "clone",
                "--quiet",
                "--no-checkout",
                "--filter=blob:none",
                f"https://github.com/{name}.git",
                str(path),
            )
            # Cache-only clones have no working tree; bare mode prevents
            # editors from interpreting absent tracked files as deletions.
            _git(path, "config", "core.bare", "true")
    _git(path, "rev-parse", "--git-dir", allow_network=allow_network)
    return path


def _resolve(path: Path, row: dict, allow_network: bool) -> str:
    ref = row.get("commit_sha")
    if ref:
        if not _SHA.fullmatch(ref):
            raise ValueError(f"Invalid commit SHA: {ref!r}")
        choices = [ref]
    elif row.get("default_branch"):
        branch = row["default_branch"]
        if (
            not isinstance(branch, str)
            or branch.startswith("-")
            or any(c in branch for c in "\x00\n\r")
        ):
            raise ValueError("Invalid default_branch")
        choices = [f"refs/remotes/origin/{branch}", f"refs/heads/{branch}"]
    else:
        choices = ["HEAD"]
    errors = []
    for ref in choices:
        try:
            sha = (
                _git(
                    path,
                    "rev-parse",
                    "--verify",
                    "--end-of-options",
                    f"{ref}^{{commit}}",
                    allow_network=allow_network,
                )
                .decode()
                .strip()
            )
            if _SHA.fullmatch(sha):
                return sha
        except RuntimeError as exc:
            errors.append(str(exc))
    raise RuntimeError(f"Could not resolve frozen source ref: {errors}")


def collect_snapshots(
    selected: list[dict],
    output: Path,
    cache: Path,
    *,
    history_start: str | None = None,
    history_end: str | None = None,
    interval_months: int = 6,
    history_repos: int = 10,
    include_tests: bool = False,
    include_vendored: bool = False,
    include_generated: bool = False,
    allow_network: bool = True,
) -> list[dict]:
    """Freeze current refs and inventory complete trees at sampled moments.

    Sources are content-addressed, manifests are replaced only after every
    selected repository succeeds, and refs are pinned before file collection
    so interrupted retries use the original code.
    """
    output, cache = Path(output), Path(cache).resolve()
    dates = _dates(history_start, history_end, interval_months)
    if (
        isinstance(history_repos, bool)
        or not isinstance(history_repos, int)
        or history_repos < 0
    ):
        raise ValueError("history_repos must be nonnegative")
    rows = sorted(
        selected,
        key=lambda row: (
            row.get("selection_rank", 0),
            (row.get("full_name") or row.get("repo", "")).lower(),
        ),
    )
    names = [
        validate_repo_name(row.get("full_name") or row.get("repo")) for row in rows
    ]
    if not names or len({name.lower() for name in names}) != len(names):
        raise ValueError("Selected repositories must be nonempty and unique")
    policy = {
        "history_start": history_start,
        "history_end": history_end,
        "interval_months": interval_months,
        "history_repos": history_repos,
        "include_tests": include_tests,
        "include_vendored": include_vendored,
        "include_generated": include_generated,
        "historical_clock": "first_parent_committer_utc_end_of_day",
    }
    identity = {
        "schema_version": 1,
        "selection_sha256": hash_json(rows),
        "policy": policy,
    }
    pins_path = output / "pins.json"
    if pins_path.exists():
        pins = read_json(pins_path)
        if any(pins.get(key) != value for key, value in identity.items()):
            raise ValueError(
                "Repository pins/policy are frozen; use a different output directory"
            )
    else:
        pins = dict(identity, repositories={})
        write_json(pins_path, pins)
    snapshots: list[dict] = []
    files: list[dict] = []
    sources = output / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    for index, (row, name) in enumerate(zip(rows, names)):
        print(
            f"[{index + 1}/{len(rows)}] Acquire pinned snapshots: {name}",
            file=sys.stderr,
            flush=True,
        )
        path = _repo_path(row, cache, allow_network)
        pin = pins["repositories"].get(name)
        if pin is None:
            pin = {
                "commit_sha": _resolve(path, row, allow_network),
                "snapshot_date": str(now_utc())[:10],
                "clone_path": str(path),
            }
            pins["repositories"][name] = pin
            write_json(pins_path, pins)
        else:
            # Fail if the pinned object disappeared rather than substituting
            # today's HEAD and changing the experiment on a resumed run.
            _git(
                path,
                "cat-file",
                "-e",
                pin["commit_sha"] + "^{commit}",
                allow_network=allow_network,
            )
        requests: list[tuple[str, str, str | None]] = [
            ("current", pin["snapshot_date"], pin["commit_sha"])
        ]
        if index < history_repos and dates:
            chain = []
            log = _git(
                path,
                "log",
                "--first-parent",
                "--format=%H %ct",
                pin["commit_sha"],
                allow_network=allow_network,
            ).decode("ascii")
            for line in log.splitlines():
                sha, timestamp = line.split()
                chain.append((sha, int(timestamp)))
            for date in dates:
                cutoff = int(
                    dt.datetime.combine(
                        date, dt.time.max, tzinfo=dt.timezone.utc
                    ).timestamp()
                )
                # Walk chain order, not timestamp sort: clocks can be skewed,
                # and an unmerged branch must never supply a sampled commit.
                sha = next(
                    (sha for sha, timestamp in chain if timestamp <= cutoff), None
                )
                requests.append(("history", date.isoformat(), sha))
        inventory_cache: dict[str, tuple[list[dict], str | None, str | None]] = {}
        for kind, date, sha in requests:
            snapshot_id = hash_json(
                {"repo": name, "commit_sha": sha, "snapshot_date": date, "kind": kind}
            )[:24]
            base = {
                "snapshot_id": snapshot_id,
                "repo": name,
                "commit_sha": sha,
                "snapshot_date": date,
                "kind": kind,
            }
            if sha is None:
                snapshots.append(
                    dict(
                        base,
                        python_floor=None,
                        python_floor_source=None,
                        included_files=0,
                        sloc_total=0,
                        status="before_repository_history",
                    )
                )
                continue
            if sha not in inventory_cache:
                tree = _tree(path, sha, allow_network)
                python_paths = []
                for filename in sorted(tree):
                    if not filename.endswith(".py"):
                        continue
                    flags = classify_path(filename)
                    if (
                        (flags.is_test and not include_tests)
                        or (flags.is_vendored and not include_vendored)
                        or (flags.is_generated and not include_generated)
                    ):
                        continue
                    python_paths.append(filename)
                metadata_paths = [
                    filename for filename in tree if _metadata_path(filename)
                ]
                blob_data = _read_blobs(
                    path,
                    [tree[filename][0] for filename in python_paths + metadata_paths],
                    allow_network,
                )
                metadata = {
                    filename: _text(blob_data[tree[filename][0]])
                    for filename in metadata_paths
                }
                floor, floor_source = _python_floor(metadata)
                entries = []
                for filename in python_paths:
                    raw = blob_data[tree[filename][0]]
                    digest = hashlib.sha256(raw).hexdigest()
                    destination = sources / f"{digest}.py"
                    if destination.exists():
                        if (
                            hashlib.sha256(destination.read_bytes()).hexdigest()
                            != digest
                        ):
                            raise ValueError(
                                f"Corrupted immutable source cache: {destination}"
                            )
                    else:
                        # This is generated data, not an edit to repository
                        # source. Exclusive creation protects cached bytes.
                        with destination.open("xb") as stream:
                            stream.write(raw)
                    flags = classify_path(filename)
                    metrics = line_metrics(_text(raw))
                    category = (
                        "vendored"
                        if flags.is_vendored
                        else (
                            "generated"
                            if flags.is_generated
                            else "test" if flags.is_test else "production"
                        )
                    )
                    entries.append(
                        {
                            "file_path": filename,
                            "content_sha256": digest,
                            "source_path": f"sources/{digest}.py",
                            "sloc": metrics.sloc,
                            "loc": metrics.loc,
                            "category": category,
                            "is_test": flags.is_test,
                            "is_vendored": flags.is_vendored,
                            "is_generated": flags.is_generated,
                        }
                    )
                inventory_cache[sha] = entries, floor, floor_source
            entries, floor, floor_source = inventory_cache[sha]
            files.extend(
                dict(entry, snapshot_id=snapshot_id, repo=name, commit_sha=sha)
                for entry in entries
            )
            snapshots.append(
                dict(
                    base,
                    python_floor=floor,
                    python_floor_source=floor_source,
                    included_files=len(entries),
                    sloc_total=sum(entry["sloc"] for entry in entries),
                    status="ok",
                )
            )
        repository_snapshots = [
            snapshot for snapshot in snapshots if snapshot["repo"] == name
        ]
        print(
            f"[{index + 1}/{len(rows)}] {name}: {len(repository_snapshots)} snapshots, pinned {pin['commit_sha'][:12]}",
            file=sys.stderr,
            flush=True,
        )
    # common writers use temporary siblings and atomic replacement. Both
    # manifests are built in memory so partial acquisition never looks final.
    write_jsonl(output / "files.jsonl", files)
    write_jsonl(output / "snapshots.jsonl", snapshots)
    return snapshots
