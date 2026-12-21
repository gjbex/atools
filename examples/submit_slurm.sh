#!/usr/bin/env bash

# Run from the examples directory with the site installation on PATH.
array_ids=$(arange --data data.csv) || exit 1
if [ -n "$array_ids" ]; then
    sbatch --array="$array_ids" test.slurm
fi
