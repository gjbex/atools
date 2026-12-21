# Installation

## Requirements
`atools` requires Python 3.9 or later and uses only the standard library.
For a shared installation, choose a system interpreter available at the
same path on login and compute nodes. Check its version on both.

Supported queue systems and schedulers:

* PBS torque,
* Moab (Adaptive Computing),
* SUN Grid Engine,
* Slurm workload manager.


## Installation
After downloading a release from
[GitHub](https://github.com/gjbex/atools/releases) and unpacking, simply
run
```bash
$ ./configure --prefix=<install-path>
$ make install
```
`./configure` checks `python3` and then `python` on your `PATH` and records
the first compatible interpreter in `conf/atools_python.sh`. To select the
system interpreter explicitly, for example when a virtual environment is
active during installation, run

```bash
PYTHON=/usr/bin/python3 ./configure --prefix="$HOME/atools"
```

Quote paths that contain spaces. Every wrapper reads the installation's
`conf/atools_python.sh` and checks that the configured interpreter is
executable. If the file is missing or the interpreter has moved, the
command reports an error on standard error and exits without running
the Python command. Reconfigure and reinstall with a working interpreter.
Setting `PYTHON` in the job environment does not override this check.

Slurm is the default scheduler. Use `./configure --with-batchsystem=SYSTEM`
to select a batch system. The supported values for `SYSTEM` are

* `torque` for PBS torque,
* `moab` for Adaptive Computing Moab,
* `sge` for SUN Grid Engine,
* `slurm` for Slurm workload manager.

One can also specify the default shell `atools` will assume for job scripts
at installation time by using the `--with-shell` configure option.  It
defaults to `bash`, but `sh`, `csh`, and `tcsh` are also accepted.  Note
that all relevant `atools` commands have a `--shell` option which overrides
the installation default.

In addition, one can set the default reduce mode as either `text` or `csv`
using the `--with-reducemode` configure option.  Again, `areduce` has a
`--mode` option to override this at any time.

Note that a reinstall is not required to change these installation default,
you can simply edit the `conf/atools.conf` file to modify `atools`
behavior after installation.


## Usage
Ensure that the `bin` directory is in your path when executing `atools`
commands, i.e., by adding it to the `PATH` environment variable.

The wrappers use the interpreter selected at installation. Users can
choose modules and virtual environments for their applications without
loading a Python module or activating a virtual environment for `atools`.

All six commands accept `--version` without job arguments or scheduler
variables. For example, check which release is on your `PATH` with

```bash
$ arange --version
arange (atools) 1.6.0
```

## Verify recovery on Slurm

The source archive includes `test/verify_slurm.py`. Run it from the
unpacked directory on a submission host with Python 3.9 or later.
`make install` leaves the verifier in the source tree. You can also
copy this standalone script to the cluster.

Use the prefix you passed to `./configure`. The installation, its Python
interpreter and the working directory must be accessible from compute
nodes. Choose a writable shared directory for the evidence. This preview
assumes a shared home directory and submits no jobs.

```bash
python3 test/verify_slurm.py --prefix "$HOME/atools" --work-dir "$HOME"
```

Check the generated `array.sh` and submission commands. For a live run
you need `sbatch` and access to per-task accounting through `sacct --array`.
Add site options such as `--account PROJECT` or `--partition PARTITION`
as needed. Use `--help` for the full list.

```bash
python3 test/verify_slurm.py --prefix "$HOME/atools" --work-dir "$HOME" --submit
```

This submits three tasks, then retries task 2 if the first checks pass.
Each task requests one CPU and two minutes by default. **Two failures
are intentional.** The verifier compares Slurm exit codes with the task
logs and checks the ranges from `arange` with and without `--redo`.

Keep the command running until it prints `PASS` or reports a failure.
Each invocation creates a separate evidence directory containing
`report.txt` and `commands.log`. The default timeout is 1,800 seconds
per array, including queue time. A timeout does not cancel jobs. Check
the recorded job IDs with `squeue` and `sacct` before submitting again.
