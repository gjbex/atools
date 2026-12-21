#!/usr/bin/env bash
#SBATCH --nodes=1 --ntasks=1
#SBATCH --time=00:05:00

cd "${SLURM_SUBMIT_DIR:?}" || exit 1
set -e
assignments=$(aenv --shell bash --data data.csv)
eval "$assignments"
alog --state start

status=0
awk -v a="${alpha:?}" -v b="${beta:?}" -v c="${gamma:?}" \
    'BEGIN { print a "," b "," c "," a+b+c }' > "out-${SLURM_ARRAY_TASK_ID}.txt" || status=$?
if ! alog --state end --exit "$status"; then
    echo "Could not log the task outcome" >&2
    if [ "$status" -eq 0 ]; then
        exit 1
    fi
fi
exit "$status"
