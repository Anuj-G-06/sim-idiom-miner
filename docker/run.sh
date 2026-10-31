#!/usr/bin/env bash
# Run the rule-writing agent one Python release at a time, in that release's image.
#
#   docker/run.sh              # 3.6 ... 3.15, in order
#   docker/run.sh 3.12 3.13    # these releases, in order
#
# Each run has its own folders, named by RUN (default: the Bedrock model ID): release v starts
# from the previous release's rules, dataset/python/rules/<run>/<v-1>/, copied
# to dataset/python/rules/<run>/<v>/, which the agent then changes. Every tool
# call is logged to dataset/python/agent_runs/<run>/<v>/tool_calls.jsonl, and
# the agent's final reply to summary.txt. A release whose rules already exist is
# refused, so a run never overwrites earlier results.
#
# The container can reach only Bedrock: it sits on an internal network whose one
# way out is the egress proxy, which forwards to bedrock-runtime and nothing
# else. It authenticates with a Bedrock API key, which can call Bedrock and
# nothing else in the account; it is passed by name from the host environment.
#
#   AWS_BEARER_TOKEN_BEDROCK   required: the Bedrock API key
#   MODEL_ID                   default moonshot.kimi-k2-thinking
#   RUN                        output folder name, default MODEL_ID
#   AWS_REGION                 default us-east-1
#   MAX_TOKENS                 output cap per reply, default Bedrock's (too small for Claude)
#   FROM_SCRATCH               set to 1: every release starts with no rules (ablation)
set -euo pipefail
cd "$(dirname "$0")/.."

all=(3.6 3.7 3.8 3.9 3.10 3.11 3.12 3.13 3.14 3.15)
versions=("$@")
[ ${#versions[@]} -eq 0 ] && versions=("${all[@]}")
region=${AWS_REGION:-us-east-1}
model=${MODEL_ID:-moonshot.kimi-k2-thinking}
run=${RUN:-$model}
proxy_image=harbor-prebuilt:harbor-docker-egress-control-sidecar--c08979aaa1949ff7
net=idiom-agent-net
proxy=idiom-egress-${run//./-}  # one per run, so runs can go in parallel

# the network with no way out, and the proxy that is its only exit; the proxy is
# started fresh every run, since a long-lived one keeps stale DNS when the host's
# network changes
docker network inspect "$net" >/dev/null 2>&1 || docker network create --internal "$net" >/dev/null
docker rm -f "$proxy" >/dev/null 2>&1 || true
docker run -d --name "$proxy" "$proxy_image" \
  -L "http://:8080?bypass=~bedrock-runtime.$region.amazonaws.com" >/dev/null
docker network connect "$net" "$proxy"

if [ -z "${AWS_BEARER_TOKEN_BEDROCK:-}" ]; then
  echo "set AWS_BEARER_TOKEN_BEDROCK (a Bedrock API key) first" >&2
  exit 1
fi

for v in "${versions[@]}"; do
  rules=dataset/python/rules/$run/$v
  logs=dataset/python/agent_runs/$run/$v
  if [ -e "$rules" ]; then
    echo "rules for $v already exist in $rules; not overwriting" >&2
    exit 1
  fi

  # the release before v, whose rules v starts from (3.6 starts empty)
  prev=""
  for e in "${all[@]}"; do [ "$e" = "$v" ] && break; prev=$e; done
  [ -n "${FROM_SCRATCH:-}" ] && prev=""
  if [ -n "$prev" ] && [ ! -d "dataset/python/rules/$run/$prev" ]; then
    echo "$v starts from $prev's rules, but $prev has not been run yet" >&2
    exit 1
  fi

  mkdir -p "$rules" "$logs"
  [ -n "$prev" ] && cp "dataset/python/rules/$run/$prev"/*.yml "$rules"/ 2>/dev/null || true

  docker run --rm --network "$net" --read-only --tmpfs /tmp \
    -e AWS_BEARER_TOKEN_BEDROCK -e AWS_REGION="$region" -e MODEL_ID="$model" -e MAX_TOKENS \
    -e HTTPS_PROXY="http://$proxy:8080" -e HTTP_PROXY="http://$proxy:8080" -e PYTHONUNBUFFERED=1 \
    --user "$(id -u):$(id -g)" -v "$PWD/$rules:/rules" -v "$PWD/$logs:/logs" \
    "idiom-agent:py$v" /opt/agent/bin/python -m sim_miner.agent.rule_writer |
    tee "$logs/summary.txt"
done
