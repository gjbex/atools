#!/usr/bin/env bash
#SBATCH --nodes=1 --ntasks=1
#SBATCH --time=00:05:00

cd "${SLURM_SUBMIT_DIR:?}" || exit 1
set -e
assignments=$(aenv --shell bash --data data_one_column.csv --no_sniffer)
eval "$assignments"
echo "running on $(hostname)"
echo "file = ${file:?}"
