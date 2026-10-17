#!/usr/bin/env bash
# Build the agent image for each Python version: idiom-agent:py<v>.
#
#   docker/build.sh            # 3.6 ... 3.15
#   docker/build.sh 3.12       # one version
#
# Each build context holds only dataset/python/pydocs/<v>, so nothing else in
# the repo (validation sets, later versions) can end up in an image. Each base
# image is resolved to a digest first and built FROM that digest; the digests
# are recorded in docker/images.lock.
set -euo pipefail
cd "$(dirname "$0")/.."

versions=("$@")
[ ${#versions[@]} -eq 0 ] && versions=(3.6 3.7 3.8 3.9 3.10 3.11 3.12 3.13 3.14 3.15)

for v in "${versions[@]}"; do
  ctx=$(mktemp -d)
  trap 'rm -rf "$ctx"' EXIT
  cp -r "dataset/python/pydocs/$v" "$ctx/pydocs"
  base="python:$v-slim@$(docker buildx imagetools inspect "python:$v-slim" --format '{{json .Manifest.Digest}}' | tr -d '"')"
  docker build --file docker/Dockerfile --build-arg "BASE=$base" --build-arg "PYTHON_VERSION=$v" \
    --tag "idiom-agent:py$v" "$ctx"
  rm -rf "$ctx"
  touch docker/images.lock
  grep -v "^idiom-agent:py$v " docker/images.lock > docker/images.lock.tmp || true
  echo "idiom-agent:py$v $base" >> docker/images.lock.tmp
  sort -V docker/images.lock.tmp > docker/images.lock && rm docker/images.lock.tmp
done
