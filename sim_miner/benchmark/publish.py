"""IdiomBench on the Hugging Face Hub (#53): build the configurations, write the card, push.

    uv run --extra publish python -m sim_miner.benchmark.publish build            # data/processed/hf/
    uv run --extra publish python -m sim_miner.benchmark.publish push OWNER/NAME  # created private

Four configurations, each typed Parquet whose columns are listed in FIELDS:

    idioms        the catalogue: one row per idiom, its PEP and the release that introduced it
    curated       examples with their code. train: code blocks from the PEPs
                  (dataset/python/pydocs). validation: the tests of pyupgrade, Ruff, CPython and
                  the typing conformance suite, and the project's synthetic examples
    wild          idiom matches in the mined repositories at their pinned commits, as
                  references (repository, commit, file, lines), never the code: build.py's rule
    repositories  one row per mined repository, with its split

The configurations share one vocabulary: `repo` is owner/name; `idiom_id`, `pep` and
`introduced_in` come from the catalogue; `form` is modern, legacy, unchanged or other. FIELDS
gives every column its type and its description, so the Parquet schema and the card's field
tables come from one place. The wild split is by repository, within each star band, so no
repository is in two splits and every band is in every split.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

from .. import paths
from ..corpus.version import parse as parse_version
from ..profile.run import load_meta
from .build import read_repo_content
from .hits import _NO_IGNORE, _binary, write_cli_rules

OUT = paths.PROCESSED / "hf"
SEED = 53  # the issue's number
FRACTIONS = (0.7, 0.15, 0.15)
SPLITS = ("train", "validation", "test")
CHUNK = 500  # files read from git and scanned at once, as in hits.py
BATCH = 200_000  # rows per Parquet row group
REPO_ID = "REPO_ID"  # replaced by the Hub id at push time

# Where each curated source goes, and its licence. pydocs rows are code blocks from PEPs.
SOURCES = {
    "pydocs": ("train", "public domain or CC0-1.0"),
    "pyupgrade_tests": ("validation", "MIT"),
    "ruff_tests": ("validation", "MIT"),
    "cpython_tests": ("validation", "PSF-2.0"),
    "typing_tests": ("validation", "PSF-2.0"),
    "synthetic_tests": ("validation", "MIT"),  # written for this project, under its licence
}

# Every column of every configuration: (name, type, description). The order is the column order.
FIELDS = {
    "idioms": (
        ("idiom_id", "string", "the idiom's name, the key every configuration shares"),
        ("pep", "int32", "the PEP that introduced it"),
        ("extra_peps", "list<int32>", "other PEPs it also draws on"),
        ("title", "string", "the PEP's title"),
        ("bucket", "string", "its group, such as `strings` or `typing`"),
        ("introduced_in", "string", "the Python release that introduced it, such as `3.10`"),
        ("modern", "string", "its form, in short"),
        ("legacy", "string", "the form it replaces, in short, where there is one"),
        ("superseded_by", "int32", "the PEP of a later idiom that replaces it, if any"),
        ("notes", "string", "notes on measuring it"),
        ("kind", "string", "`static` (mostly the typing PEPs) or `dynamic` (language constructs and library "
                           "features, such as f-strings, `match` and `zoneinfo`), as the project's taxonomy "
                           "groups them"),
    ),
    "curated": (
        ("example_id", "string", "a stable id: a hash of the source, idiom, form and code"),
        ("source", "string", "`pydocs` (code blocks from the PEPs), `pyupgrade`, `ruff`, `cpython`, `typing` "
                             "or `synthetic`"),
        ("idiom_id", "string", "the idiom, as in `idioms`"),
        ("pep", "int32", "the PEP that introduced the idiom"),
        ("introduced_in", "string", "the Python release that introduced the idiom"),
        ("form", "string", "`modern` (the idiom), `legacy` (the form it replaces) or `unchanged` (a test case "
                           "a tool must leave alone, because it only looks like the idiom or its legacy form)"),
        ("code", "string", "the example's code, verbatim from its source"),
        ("origin", "string", "where in the source: a PEP file and line, a test id, or a path in the upstream "
                             "repository"),
        ("note", "string", "the reviewer's note on a PEP block"),
        ("rewrites_to", "string", "for a pyupgrade legacy case, the `example_id` of what pyupgrade rewrites it to"),
        ("python_versions", "list<string>", "every Python version the source filed the example under"),
        ("tool_target_version", "string", "the target version the tool's test set, if it set one"),
        ("imports_added", "list<string>", "standard-library imports added to a pyupgrade case so it runs alone"),
        ("runs", "bool", "for a PEP block, whether it runs as is under the first version it was filed under; "
                         "most PEP snippets leave out their imports"),
        ("repaired", "bool", "for a PEP block, whether `...` was added to a body that held only comments"),
        ("upstream", "string", "the upstream repository, at the commit or tag the examples were taken from"),
        ("license", "string", "the licence of the example's source"),
    ),
    "wild": (
        ("instance_id", "string", "a stable id: a hash of the repository, commit, file, lines, idiom and form"),
        ("repo", "string", "the repository, `owner/name`"),
        ("commit_sha", "string", "the pinned commit"),
        ("file_path", "string", "the file, from the repository's root"),
        ("line_start", "int32", "the match's first line, counted from 1"),
        ("line_end", "int32", "the match's last line, inclusive"),
        ("idiom_id", "string", "the idiom, as in `idioms`"),
        ("pep", "int32", "the PEP that introduced the idiom"),
        ("introduced_in", "string", "the Python release that introduced the idiom"),
        ("form", "string", "the form the rule matches, read from the rule's versions against the release that "
                           "introduced the idiom: `modern`, `legacy`, or `other` when they name neither"),
        ("rule_runs", "list<string>", "the agent runs whose rules matched these lines"),
        ("rule_ids", "list<string>", "those rules, as `run/rule`"),
        ("runs_covering", "int16", "how many runs have a rule for this idiom and form"),
        ("consensus", "bool", "whether most of those runs matched: the paper's rule for counting a match"),
        ("allowed_at_pin", "bool", "whether the minimum Python the project declared at the pin allows the "
                                   "idiom; null where that minimum is unknown"),
    ),
    "repositories": (
        ("repo", "string", "the repository, `owner/name`"),
        ("repo_url", "string", "its GitHub address"),
        ("commit_sha", "string", "the pinned commit"),
        ("snapshot_date", "string", "when the repository was drawn"),
        ("stars", "int32", "its stars at the snapshot"),
        ("band", "string", "its star band: `500..999`, `1000..2499`, `2500..9999` or `>=10000`"),
        ("created", "string", "the date GitHub gives for its creation"),
        ("floor_at_pin", "string", "the minimum Python it declared at the pin, if any"),
        ("py_files_at_pin", "int32", "its `.py` files at the pin"),
        ("committers", "int32", "its committers"),
        ("license", "string", "its licence, as GitHub reports it"),
        ("run", "int8", "the mining run that drew it"),
        ("split", "string", "the `wild` split its matches are in"),
    ),
}


def arrow_schema(config: str):
    """FIELDS[config] as a pyarrow schema, the one the Parquet files are written with."""
    import pyarrow as pa  # noqa: PLC0415  (the `publish` extra)

    types = {"string": pa.string(), "bool": pa.bool_(), "int8": pa.int8(), "int16": pa.int16(),
             "int32": pa.int32(), "list<string>": pa.list_(pa.string()), "list<int32>": pa.list_(pa.int32())}
    return pa.schema([(name, types[kind]) for name, kind, _ in FIELDS[config]])


def _sha(*parts) -> str:
    return hashlib.sha256("\x1f".join(map(str, parts)).encode("utf-8")).hexdigest()


def _key(version: str | None) -> int | None:
    v = parse_version(version)
    return v[0] * 1000 + v[1] if v else None


# ---- pure: what a row is ------------------------------------------------------------------


def idiom_rows(idioms_dir) -> list[dict]:
    """The catalogue, each idiom marked static or dynamic by the file it is in."""
    out = []
    for kind in ("static", "dynamic"):
        for r in json.loads((Path(idioms_dir) / ("%s.json" % kind)).read_text(encoding="utf-8")):
            row = {name: r.get(name) for name, _, _ in FIELDS["idioms"]}
            row.update(extra_peps=list(r.get("extra_peps") or []), kind=kind)
            out.append(row)
    return out


def _entries(manifest: dict):
    for idiom_id, v in manifest["idioms"].items():
        for e in v["examples"] if isinstance(v, dict) else v:
            yield idiom_id, e


def _example_id(source: str, idiom_id: str, form: str, code: str) -> str:
    return _sha(source, idiom_id, form, code)[:16]


def _rewrites(source, entries, texts) -> dict[str, str]:
    """legacy file -> the example_id of what pyupgrade rewrites it to.

    A legacy case and its rewrite share a test id and a number. Several legacy cases can
    rewrite to the same text, so the link goes from legacy to modern, never back.
    """
    by: dict[tuple, dict] = defaultdict(dict)
    for idiom_id, e in entries:
        if e.get("test") and e["kind"] in ("legacy", "modern"):
            by[(idiom_id, e["test"], Path(e["file"]).stem.rsplit("_", 1)[-1])][e["kind"]] = e["file"]
    return {sides["legacy"]: _example_id(source, idiom_id, "modern", texts[sides["modern"]])
            for (idiom_id, _, _), sides in by.items() if len(sides) == 2}


def curated_rows(language_dir) -> dict[str, list[dict]]:
    """Every curated example once, with every Python version it was filed under.

    The sources file an example under each version where it is valid, so the same text
    recurs; a row is one (source, idiom, form, text).
    """
    root = Path(language_dir)
    catalogue = {r["idiom_id"]: r for r in idiom_rows(root / "idioms")}
    out: dict[str, list[dict]] = {"train": [], "validation": []}
    for folder, (split, licence) in SOURCES.items():
        if not (root / folder).is_dir():
            continue
        source = folder.removesuffix("_tests")
        rows: dict[str, dict] = {}
        versions = sorted((p for p in (root / folder).iterdir() if p.is_dir() and parse_version(p.name)),
                          key=lambda p: parse_version(p.name))
        for vdir in versions:
            m = json.loads((vdir / "manifest.json").read_text(encoding="utf-8"))
            ref = m.get("commit") or m.get("tag")
            upstream = "%s@%s" % (m["source"], ref) if m.get("source") and ref else m.get("source")
            entries = list(_entries(m))
            texts = {e["file"]: (vdir / e["file"]).read_text(encoding="utf-8") for _, e in entries}
            rewrites = _rewrites(source, entries, texts)
            for idiom_id, e in entries:
                code = texts[e["file"]]
                key = _example_id(source, idiom_id, e["kind"], code)
                if key in rows:
                    rows[key]["python_versions"].append(vdir.name)
                    continue
                cat = catalogue.get(idiom_id, {})
                listed = m["idioms"][idiom_id]
                rows[key] = {
                    "example_id": key,
                    "source": source,
                    "idiom_id": idiom_id,
                    "pep": cat.get("pep") or (listed.get("pep") if isinstance(listed, dict) else None),
                    "introduced_in": cat.get("introduced_in"),
                    "form": e["kind"],
                    "code": code,
                    "origin": e.get("source") or e.get("test"),
                    "note": e.get("note"),
                    "rewrites_to": rewrites.get(e["file"]),
                    "python_versions": [vdir.name],
                    "tool_target_version": e.get("tested_at") or e.get("ruff_target_version"),
                    "imports_added": list(e.get("imports_added") or []),
                    "runs": e.get("runs"),
                    "repaired": e.get("repaired"),
                    "upstream": upstream,
                    "license": licence,
                }
        out[split].extend(rows.values())
    return out


_SPAN = re.compile(r"^::\w+ file=(.*?),line=(\d+),endLine=(\d+),title=(.*?)::")


def parse_github_matches(stdout: str) -> dict[str, list[tuple[str, int, int]]]:
    """file name -> [(rule key, first line, last line)], from ast-grep's GitHub report."""
    out: dict[str, list[tuple[str, int, int]]] = {}
    for line in stdout.splitlines():
        m = _SPAN.match(line)
        if m:
            name = m.group(1).replace("\\", "/").rsplit("/", 1)[-1]
            out.setdefault(name, []).append((m.group(4), int(m.group(2)), int(m.group(3))))
    return out


def span_rows(repo, sha, path, matches, meta, covering, introduced, floor) -> list[dict]:
    """One row per (lines, idiom, form), naming every rule run that found it.

    meta maps a rule key ("run/rule") to (idiom, PEP, form); covering maps (idiom, form) to
    the runs that have any rule for it, so agreement reads as k of n. introduced maps an
    idiom to its release; floor is the project's packed minimum Python at the pin, or None.
    """
    groups: dict[tuple, dict] = {}
    for key, start, end in matches:
        idiom_id, pep, form = meta[key]
        g = groups.setdefault((start, end, idiom_id, form), {"pep": pep, "runs": set(), "rules": set()})
        g["runs"].add(key.split("/", 1)[0])
        g["rules"].add(key)
    rows = []
    for (start, end, idiom_id, form), g in sorted(groups.items()):
        n = len(covering.get((idiom_id, form), ()))
        release = introduced.get(idiom_id)
        k = _key(release)
        rows.append({
            "instance_id": _sha(repo, sha, path, start, end, idiom_id, form)[:20],
            "repo": repo, "commit_sha": sha, "file_path": path, "line_start": start, "line_end": end,
            "idiom_id": idiom_id, "pep": g["pep"], "introduced_in": release, "form": form,
            "rule_runs": sorted(g["runs"]), "rule_ids": sorted(g["rules"]), "runs_covering": n,
            "consensus": 2 * len(g["runs"]) > n,
            "allowed_at_pin": (k <= floor) if (k and floor) else None,
        })
    return rows


FORM = {"new": "modern", "old": "legacy", "other": "other"}


def rule_forms(by_run: dict) -> dict[str, tuple[str, int | None, str]]:
    """"run/rule" -> (idiom, PEP, form), the form as the profile reads it.

    detect.load_rules calls every rule modern unless its metadata says otherwise, and the
    agent-written rules say it through modern_from and legacy_from instead (profile/run.py).
    """
    return {"%s/%s" % (run, rule_id): (m.idiom_id, int(m.pep) if m.pep not in (None, "") else None, FORM[m.form])
            for run, rules in by_run.items() for rule_id, m in rules.items()}


def assign_splits(repos: list[dict], seed: int, fractions: tuple[float, float, float]) -> dict[str, str]:
    """train, validation or test for each repository: within each band, in seeded-hash order."""
    out = {}
    for band in sorted({r["band"] for r in repos}):
        names = sorted((r["repo"] for r in repos if r["band"] == band), key=lambda n: _sha(seed, n))
        a = round(fractions[0] * len(names))
        b = a + round(fractions[1] * len(names))
        for i, name in enumerate(names):
            out[name] = "train" if i < a else "validation" if i < b else "test"
    return out


def band_of(stars: int) -> str:
    return "500..999" if stars < 1000 else "1000..2499" if stars < 2500 else "2500..9999" if stars < 10000 \
        else ">=10000"


def repository_rows(repos: list[dict]) -> list[dict]:
    """Run 1's repository table in the shared vocabulary, with each repository's split."""
    rows = [{"repo": r["full_name"], "repo_url": r["repo_url"], "commit_sha": r["commit_sha"],
             "snapshot_date": r["snapshot_date"], "stars": r["stars"], "band": band_of(r["stars"]),
             "created": r["first_commit_date"], "floor_at_pin": r.get("floor_last"),
             "py_files_at_pin": r.get("py_files_at_head"), "committers": r.get("committers_per_project"),
             "license": r.get("license"), "run": 1, "split": None} for r in repos]
    split_of = assign_splits(rows, SEED, FRACTIONS)
    for row in rows:
        row["split"] = split_of[row["repo"]]
    return sorted(rows, key=lambda r: r["repo"])


def fields_table(config: str) -> str:
    """FIELDS[config] as the card's markdown table."""
    return "\n".join(["| column | type | meaning |", "|---|---|---|"] +
                     ["| `%s` | %s | %s |" % (n, t, d.replace("|", "\\|")) for n, t, d in FIELDS[config]])


def card(counts: dict) -> str:
    """The dataset card: hf_card.md with this build's counts and FIELDS filled in. REPO_ID waits for push."""
    fill = {k.replace("/", "_"): f"{v:,}" for k, v in counts.items() if isinstance(v, int)}
    fill.update({"repos_%s" % s: counts["repositories_by_split"].get(s, 0) for s in SPLITS})
    by_source = sorted(counts["curated_by_source"]["validation"].items(), key=lambda kv: (-kv[1], kv[0]))
    fill["sources"] = ", ".join("%s from %s" % (f"{n:,}", s) for s, n in by_source)
    fill.update({"fields_%s" % c: fields_table(c) for c in FIELDS})
    return Path(__file__).with_name("hf_card.md").read_text(encoding="utf-8").format_map(fill)


# ---- I/O ------------------------------------------------------------------------------------


def _cli(config: Path, directory: Path) -> str:
    p = subprocess.run([_binary(), "scan", "-c", str(config), "--format", "github", "-j", "1", *_NO_IGNORE,
                        str(directory)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError("ast-grep scan exited %d: %s" % (p.returncode, p.stderr[:300]))
    return p.stdout


def _pin_scan(job) -> tuple[str, int, int]:
    """Every .py file at the pinned commit, scanned with every rule of every run.

    Rows go straight to `part`: a large repository gives hundreds of thousands, too many to
    hold in a worker and pass back.
    """
    repo, sha, floor, cache, config, meta, covering, introduced, part = job
    repo_dir = Path(cache) / repo.replace("/", "__")
    ls = subprocess.run(["git", "-C", str(repo_dir), "ls-tree", "-r", "-z", "--name-only", sha],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if ls.returncode != 0:
        raise RuntimeError("%s: git ls-tree %s failed: %s" % (repo, sha, ls.stderr[:200]))
    files = [p for p in ls.stdout.split("\0") if p.endswith(".py")]
    n = 0
    with open(part, "w", encoding="utf-8", newline="\n") as fh:
        for i in range(0, len(files), CHUNK):
            chunk = files[i:i + CHUNK]
            blobs = read_repo_content(repo_dir, [(sha, p) for p in chunk])
            names: dict[str, str] = {}
            with tempfile.TemporaryDirectory(prefix="sim-hf-") as tmp:
                for j, p in enumerate(chunk):
                    text = blobs.get((sha, p))
                    if text is not None:
                        names["%d.py" % j] = p
                        Path(tmp, "%d.py" % j).write_text(text, encoding="utf-8", newline="")
                found = parse_github_matches(_cli(config, Path(tmp))) if names else {}
            for name, p in names.items():
                for row in span_rows(repo, sha, p, found.get(name, []), meta, covering, introduced, floor):
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                    n += 1
    return repo, len(files), n


def write_parquet(dest: Path, config: str, rows) -> int:
    """Rows to Parquet under FIELDS[config]'s schema, in row groups of BATCH, zstd-compressed.

    from_pylist under an explicit schema refuses a row whose types do not fit, so a column
    cannot drift from what the card says it is.
    """
    import pyarrow as pa  # noqa: PLC0415
    import pyarrow.parquet as pq  # noqa: PLC0415

    dest.parent.mkdir(parents=True, exist_ok=True)
    schema = arrow_schema(config)
    names = [n for n, _, _ in FIELDS[config]]
    n, batch = 0, []
    with pq.ParquetWriter(dest, schema, compression="zstd") as writer:
        for r in rows:
            if list(r) != names:
                raise ValueError("%s row has columns %s, not %s" % (config, list(r), names))
            batch.append(r)
            if len(batch) == BATCH:
                writer.write_table(pa.Table.from_pylist(batch, schema=schema))
                n, batch = n + len(batch), []
        if batch or not n:
            writer.write_table(pa.Table.from_pylist(batch, schema=schema))
            n += len(batch)
    return n


def build(out: Path = OUT, cache: Path = paths.CACHE, workers: int = 8) -> dict:
    # push uploads `out` whole, so it starts empty: nothing from an earlier build rides along.
    shutil.rmtree(out, ignore_errors=True)
    counts: dict = {}
    idioms = idiom_rows(paths.IDIOMS_DIR)
    counts["idioms"] = write_parquet(out / "idioms" / "catalogue.parquet", "idioms", idioms)
    introduced = {r["idiom_id"]: r["introduced_in"] for r in idioms}

    curated = curated_rows(paths.LANGUAGE_DIR)
    for split, rows in curated.items():
        counts["curated/" + split] = write_parquet(out / "curated" / ("%s.parquet" % split), "curated", rows)
    counts["curated_by_source"] = {s: dict(Counter(r["source"] for r in rows)) for s, rows in curated.items()}

    raw = [json.loads(line) for line in paths.REPOS.read_text(encoding="utf-8").splitlines() if line.strip()]
    repos = repository_rows(raw)
    counts["repositories"] = write_parquet(out / "repositories" / "repositories.parquet", "repositories", repos)
    counts["repositories_by_split"] = dict(Counter(r["split"] for r in repos))

    meta = rule_forms(load_meta(paths.RULES, paths.IDIOMS_DIR)[0])
    covering: dict[tuple, set] = defaultdict(set)
    for key, (idiom_id, _, form) in meta.items():
        covering[(idiom_id, form)].add(key.split("/", 1)[0])
    config = write_cli_rules(paths.RULES, None, paths.INTERIM / "hf.sgrules")
    floor = {r["full_name"]: r.get("floor_last_key") for r in raw}
    # Each repository's rows land in a part file outside `out`, which is uploaded whole, and
    # are joined per split in name order, so the files do not depend on which worker ends first.
    parts = paths.INTERIM / "hf.parts"
    parts.mkdir(parents=True, exist_ok=True)
    part_of = {r["repo"]: parts / ("%s.jsonl" % r["repo"].replace("/", "__")) for r in repos}
    jobs = [(r["repo"], r["commit_sha"], floor[r["repo"]], str(cache), config, meta, dict(covering), introduced,
             str(part_of[r["repo"]])) for r in repos]
    with Pool(workers) as pool:
        for n, (repo, nfiles, nrows) in enumerate(pool.imap_unordered(_pin_scan, jobs), 1):
            print("  %3d/%d %-45s %6d files %8d matches" % (n, len(jobs), repo, nfiles, nrows), flush=True)
    import pyarrow.compute as pc  # noqa: PLC0415
    import pyarrow.parquet as pq  # noqa: PLC0415

    for s in SPLITS:
        names = [r["repo"] for r in repos if r["split"] == s]
        dest = out / "wild" / ("%s.parquet" % s)
        counts["wild/" + s] = write_parquet(dest, "wild", (
            json.loads(line) for name in names for line in part_of[name].open(encoding="utf-8")))
        counts["wild_consensus/" + s] = pc.sum(pq.read_table(dest, columns=["consensus"])["consensus"]).as_py()
    shutil.rmtree(parts)
    (out / "README.md").write_text(card(counts), encoding="utf-8", newline="\n")
    (out / "counts.json").write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
    return counts


def push(repo_id: str, out: Path = OUT) -> None:
    """Create repo_id as a private dataset, if it is not there, and upload the build."""
    from huggingface_hub import HfApi  # noqa: PLC0415  (the `publish` extra)

    readme = out / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace(REPO_ID, repo_id), encoding="utf-8", newline="\n")
    api = HfApi()
    api.create_repo(repo_id, repo_type="dataset", private=True, exist_ok=True)
    api.upload_folder(folder_path=str(out), repo_id=repo_id, repo_type="dataset",
                      commit_message="IdiomBench: curated examples and run 1's mined matches (#53)")
    print("  pushed %s to https://huggingface.co/datasets/%s (private)" % (out, repo_id))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--workers", type=int, default=8)
    p = sub.add_parser("push")
    p.add_argument("repo_id")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        print(json.dumps(build(workers=a.workers), indent=1))
    else:
        push(a.repo_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
