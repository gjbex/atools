# Configuration file

If `atools` was installed for you by your friendly local system
administrator, the installation normally includes a site configuration
in `conf/atools.conf`. Use `--conf FILE` to select a different file for one
invocation. Explicit options such as `--shell` and `--mode` take precedence
over settings in the selected file.

The configuration uses Python's `ConfigParser` format. The `global`
section contains the site defaults. A standard installation uses

```
[global]
# batch system to use
batch_system = slurm
# default reduce mode
mode = text
# default Linux shell
shell = bash
```

The supported batch systems are:

* `torque`: PBS torque,
* `moab`: Adaptive Computing Moab,
* `sge`: SUN Grid Engine,
* `slurm`: Slurm workload manager.

The supported standard reduction modes are:

* `text`: concatenate text files, assuming no header information,
* `csv`: concatenate CSV files, assuming the first line contains the
    column definitions,
* `body`: concatenate text files after skipping header and footer lines.

The supported shells are:

* `bash`: Bourn again shell
* `sh`: Bourn shell
* `tcsh`: Tennex C shell
* `csh`: C shell

The remaining sections of the configuration file should normally not be
touched, unless to add additional reduce modes, support for shells or
batch systems.
