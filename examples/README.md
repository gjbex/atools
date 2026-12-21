# Running the atools 1.6.0 examples

Work in a fresh copy of this directory. Put the installed commands on
`PATH` on both login and compute nodes. Use an installation configured
for your scheduler. Adjust resource requests and add any required account
before submitting. The examples assume Bash.

## Check parameters without a scheduler

```bash
aenv --shell bash --data data.csv --id 1
arange --data data.csv
```

The first row contains 1.0, 2.0 and 3.0. The second command reports the
full range of task IDs. Keep this CSV in its original order during retries.

## Run a small array

Choose **one** submission command for your scheduler. These commands
submit two real tasks. The `submit_*.sh` scripts submit the full CSV.

```bash
sbatch --array=1-2 test.slurm
```

```bash
qsub -t 1-2 test.pbs
```

Each script loads one row, computes its sum with awk, logs the actual
outcome and returns the application status. Check the scheduler and the
log before combining results. The last fields in `out-1.txt` and
`out-2.txt` should be 6 and 9.

```bash
areduce -t 1-2 --pattern 'out-{t}.txt' --out combined.txt
```

With the same inputs a rerun replaces the result without duplicating
rows. Retain the inputs until you have verified the result. See the
[recovery guide](../docs/arange.md) before resubmitting failed tasks.

## Other examples

* `simple.pbs` prints the task ID. `one_column.slurm` uses `--no_sniffer`
  with a single column.
* `atools.pbs` uses `data_test.csv`. Run `make` with a C compiler first
  to build `sum.exe`.
* `standard.pbs` is the original payload for [acreate](../docs/acreate.md).
  Generate a separate script using an absolute CSV path accessible on
  compute nodes. Check it before submitting.

```bash
acreate --shell bash standard.pbs --data "$PWD/data.csv" > generated.pbs &&
    bash -n generated.pbs
```
