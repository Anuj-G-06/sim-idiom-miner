#!/usr/bin/env bash
# Build the agent image for each Python version: idiom-agent:py<v>.
#
#   docker/build.sh            # 3.6 ... 3.15
#   docker/build.sh 3.12       # one version
#
# Each build context holds only dataset/python/pydocs/<v> and the project's
# code (sim_miner, no data), so nothing else in the repo (validation sets, later versions) can end
# up in an image. Base images are pinned by digest in docker/images.lock: a
# version already listed there is rebuilt from that digest; a new one is
# resolved and added.
set -euo pipefail
cd "$(dirname "$0")/.."

all=(3.6 3.7 3.8 3.9 3.10 3.11 3.12 3.13 3.14 3.15)
versions=("$@")
[ ${#versions[@]} -eq 0 ] && versions=("${all[@]}")
touch docker/images.lock

for v in "${versions[@]}"; do
  # interpreters for every earlier version uv provides (3.8+)
  earlier=()
  for e in "${all[@]}"; do
    [ "$e" = "$v" ] && break
    [ "${e#3.}" -ge 8 ] && earlier+=("$e")
  done

  base=$(awk -v t="idiom-agent:py$v" '$1 == t {print $2}' docker/images.lock)
  if [ -z "$base" ]; then
    base="python:$v-slim@$(docker buildx imagetools inspect "python:$v-slim" --format '{{json .Manifest.Digest}}' | tr -d '"')"
    echo "idiom-agent:py$v $base" >> docker/images.lock
    sort -V docker/images.lock -o docker/images.lock
  fi

  ctx=$(mktemp -d)
  trap 'rm -rf "$ctx"' EXIT
  cp -r "dataset/python/pydocs/$v" "$ctx/pydocs"
  # the agent's manifest lists only the idioms, their PEPs and example files; the full
  # one, with each block's provenance and the dropped blocks, stays in the dataset
  python3 - "$ctx/pydocs/manifest.json" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1]))
m["idioms"] = {
    i: {"pep": e["pep"], "docs": e["docs"], "examples": [x["file"] for x in e["examples"]]}
    for i, e in m["idioms"].items()
}
json.dump(m, open(sys.argv[1], "w"), indent=2)
EOF
  # the project's code, installed as a package: tracked or new files, never ignored ones
  mkdir "$ctx/src"
  git ls-files -z --cached --others --exclude-standard -- pyproject.toml README.md LICENSE sim_miner |
    while IFS= read -r -d '' f; do [ -e "$f" ] && cp --parents "$f" "$ctx/src"; done
  docker build --file docker/Dockerfile --build-arg "BASE=$base" --build-arg "PYTHON_VERSION=$v" \
    --build-arg "EARLIER=${earlier[*]}" --tag "idiom-agent:py$v" "$ctx"
  rm -rf "$ctx"
done
