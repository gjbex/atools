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
