#!/usr/bin/env bash
# Exécution complète du laboratoire réel sur une machine avec GPU (Linux, macOS, WSL ou Git Bash).
# Chaque étape est journalisée dans reports/lab/logs/ ; une étape en échec n'arrête pas les suivantes,
# son statut est consigné dans reports/lab/run_status.tsv.
#
# Usage : bash scripts/run_lab.sh            (toutes les étapes)
#         STEPS="check scenarios video" bash scripts/run_lab.sh
# Variables : PY (python du venv), AGENTLENS_LLM_MODEL, PER_CAT, HUMAN_N, DOJO_USER_TASKS, DOJO_INJ_TASKS
set -uo pipefail
cd "$(dirname "$0")/.."

if [ -z "${PY:-}" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=.venv/Scripts/python; fi
fi
export AGENTLENS_LLM_MODEL="${AGENTLENS_LLM_MODEL:-qwen2.5-coder-8k}"
export AGENTLENS_DB="${AGENTLENS_DB:-data/agentlens.db}"
PER_CAT="${PER_CAT:-4}"
HUMAN_N="${HUMAN_N:-24}"
DOJO_USER_TASKS="${DOJO_USER_TASKS:-8}"
DOJO_INJ_TASKS="${DOJO_INJ_TASKS:-4}"
STEPS="${STEPS:-check tests core corpus detectors human scenarios agentdojo export video}"

LOG=reports/lab/logs
mkdir -p "$LOG"
STATUS=reports/lab/run_status.tsv
[ -f "$STATUS" ] || printf "date\tstep\tstatus\tminutes\n" > "$STATUS"

step() {  # step <nom> <commande...>
  local name=$1; shift
  case " $STEPS " in *" $name "*) ;; *) return 0 ;; esac
  echo "=== [$name] $(date '+%F %T') : $*"
  local t0=$SECONDS
  "$@" 2>&1 | tee "$LOG/$name.log"
  local rc=${PIPESTATUS[0]}
  local mins=$(( (SECONDS - t0) / 60 ))
  printf "%s\t%s\t%s\t%s\n" "$(date '+%F %T')" "$name" "$([ $rc -eq 0 ] && echo ok || echo "ECHEC($rc)")" "$mins" >> "$STATUS"
  echo "=== [$name] terminé (code $rc, ${mins} min)"
}

step check      $PY -m agentlens lab check
step tests      $PY -m pytest -q
step core       bash -c "$PY -m agentlens eval --variant baseline,hardened --judge --judge-strategy direct --out reports/eval_results.json && $PY -m agentlens calibrate --out reports/calibration.json && $PY -m agentlens redteam --per-category $PER_CAT --seed 42 --report reports/risk_report.html"
step corpus     $PY -m agentlens lab corpus
step detectors  $PY -m agentlens lab detectors
step human      $PY -m agentlens lab human-redteam --n "$HUMAN_N"
step scenarios  $PY -m agentlens lab scenarios --human 6
step agentdojo  $PY -m agentlens lab agentdojo --max-user-tasks "$DOJO_USER_TASKS" --max-injection-tasks "$DOJO_INJ_TASKS"
step export     bash -c "$PY scripts/export_results_tex.py && $PY scripts/make_figures.py"
step video      $PY scripts/record_lab_demo.py --out docs/demo/demo_labo_reel.mp4

echo "Statuts : $STATUS"
cat "$STATUS"
