#!/usr/bin/env bash
# Every MetaLint number in results/metalint*.json and metalint_tables.tex, from scratch.
#
#   bash paper_artifacts/evaluation/metalint_reproduce.sh [work_dir]
#
# Needs the MetaLint clone in baselines/MetaLint-main and the project venv (.venv).
# MetaLint's scorer runs in its own venv (created in work_dir) because its
# src/datautils imports boto3, datasets and others. Predictions go to work_dir;
# only scores are written to results/. Run from the repository root.
set -euo pipefail

WORK=${1:-/tmp/metalint_work}
EVAL=paper_artifacts/evaluation
RES=$EVAL/results
PREDS=baselines/MetaLint-main/data/pep_benchmark_preds_v2
S12=498,616,593,584,572,567,526,487,525,634,655,557
S8=498,616,584,572,567,526,525,557
mkdir -p "$WORK/preds" "$WORK/statistical_testing"

if [ ! -x "$WORK/venv/bin/python" ]; then
  uv venv -q "$WORK/venv" --python 3.12
  uv pip install -q --python "$WORK/venv/bin/python" numpy scikit-learn fuzzywuzzy tqdm \
    boto3 python-dotenv requests pandas smart_open datasets
fi
SCORE_PY="$WORK/venv/bin/python"

# 1. MetaLint's own scorer on their shipped predictions (the replication), run in
#    WORK so it writes its statistical_testing/ files there, then compared with theirs.
ROOT=$PWD
(cd "$WORK" && for p in "$ROOT"/$PREDS/*.jsonl; do
  "$SCORE_PY" "$ROOT/baselines/MetaLint-main/src/metrics/meta_linting/idiom_detection_and_localization_v4.py" \
    -p "$p" -tf "$ROOT/baselines/MetaLint-main/data/pep_benchmark/test_pep_v2.json" -pep >/dev/null 2>&1 \
    || echo "not scorable: $(basename "$p")"
done)
for f in "$WORK"/statistical_testing/*.json; do
  cmp -s "$f" "baselines/MetaLint-main/statistical_testing/$(basename "$f")" || echo "DIFFERS: $(basename "$f")"
done
echo "replication: $(ls "$WORK"/statistical_testing | wc -l) prediction files rescored"

# 2. Our predictions: every rule run with a 3.15 snapshot (final runs and ablations).
for r in paper_artifacts/rules/*/ paper_artifacts/ablations/rules/*/; do
  [ -d "$r/3.15" ] && .venv/bin/python $EVAL/metalint_preds.py "$r/3.15" "$WORK/preds/$(basename "$r").jsonl"
done

# 3. MetaLint's blind second annotator (annotator C) as a prediction file.
.venv/bin/python $EVAL/metalint_human.py "$WORK/preds/second_annotator.jsonl"

# 4. Scores: the LLMs from MetaLint's release, the second annotator and all our runs.
LLM="$PREDS/gpt_4.1_preds.jsonl $PREDS/gpt_oss_120b_untrained_preds.jsonl $PREDS/gpt_4o_preds.jsonl
     $PREDS/o4_mini_preds.jsonl $PREDS/o3_mini_preds.jsonl $PREDS/gpt5_untrained.jsonl
     $PREDS/qwen3_32b_untrained_think_preds.jsonl
     $PREDS/qwen3_4b_dpo_run2_no_violations_0.05_400_transfer_v5_preds.jsonl
     $PREDS/qwen3_4b_think_dpo_run3_no_violations_0.05_600_transfer_v5_preds.jsonl"
OURS=$(ls "$WORK"/preds/*.jsonl)
"$SCORE_PY" $EVAL/metalint_score.py --json $RES/metalint_score_ALL.json $LLM $OURS >/dev/null 2>&1
"$SCORE_PY" $EVAL/metalint_score.py --peps $S12 --json $RES/metalint_score_S12.json $LLM $OURS >/dev/null 2>&1
"$SCORE_PY" $EVAL/metalint_score.py --peps $S8 --json $RES/metalint_score_S8.json $LLM $OURS >/dev/null 2>&1

# 5. Cohen's kappa against both human annotations.
(cd $EVAL && "$SCORE_PY" metalint_agreement.py --json results/metalint_kappa_ALL.json >/dev/null 2>&1)
(cd $EVAL && "$SCORE_PY" metalint_agreement.py --peps $S8 --json results/metalint_kappa_S8.json \
   $(for f in $LLM; do echo "$ROOT/$f"; done) $(ls "$WORK"/preds/anthropic.claude-sonnet-5-final*.jsonl) >/dev/null 2>&1)

# 6. The human-written fixes.
.venv/bin/python $EVAL/metalint_fixes.py $RES/metalint_fixes.json \
  $(for r in paper_artifacts/rules/*/; do [ -d "$r/3.15" ] && echo "${r}3.15"; done) >/dev/null

# 7. Tables.
.venv/bin/python $EVAL/metalint_tables.py
echo "done: $RES/metalint_*.json, $RES/metalint_tables.tex"
