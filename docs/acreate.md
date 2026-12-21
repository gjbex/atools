# Adding atools features using templates

Although the modifications required to use `atools` are fairly simple,
they involve some steps that may be unfamiliar to the casual user.

`acreate` adds everything required to use `atools` effectively to an
existing job script.  By default, it will insert the `PATH` redefinition
to use the `atools` commands, and the logging of start and end events.
Suppose the original job script is called `jobscript.slurm`, then the command
to generate the file annotated for `atools` is:

```bash
$ acreate  jobscript.slurm  >  jobscript_atools.slurm
```

If `aenv` is to be used, in addition to logging, you simply add the
`--data` option:
```bash
$ acreate  --data data.csv --  jobscript.slurm  > jobscript_atools.slurm
```

The selected configuration determines the shell syntax for assignments.
Use `--shell` to override it. The bundled template requires Bash. For
other shells, supply a custom template with the appropriate syntax for
loading variables and logging the exit status.

```bash
$ acreate --shell bash --conf site.conf jobscript.slurm --data data.csv > jobscript_atools.slurm
```

When you specify `--conf`, the generated script passes the absolute
configuration path to `aenv` and `alog`. Make sure compute nodes can read
that path. Custom templates supplied via `--tmpl` can use `{alog}` in place
of a hard-coded `alog` command to pass the same override.

## Job failures

Regenerate from the original application script, without any previously
inserted logging. Write a new file and check it before replacing a
working job script. Review custom templates separately.

```bash
acreate --shell bash jobscript.slurm --data data.csv > job-1.6.slurm &&
    bash -n job-1.6.slurm
```

Check that the data path is readable from the job's initial working
directory. Setup runs before any `cd` in the application script.
Review [scheduler dependencies](arange.md#dependencies-after-a-failure)
because the new job can return a failure where an older one returned zero.

* With `--data`, the generated script checks that `aenv` succeeded before
  evaluating its shell assignments. A failed export stops the job, even
  when later assignments would succeed. Setup or start logging failures
  prevent the application from running and return a nonzero status.
* On normal return, the final command determines the status passed to
  `alog` and the scheduler. Check earlier commands explicitly if their
  failure should invalidate the result.
* With `set -e`, the template uses Bash's `ERR` trap to log a command
  failure that would terminate the script. The template enables `set -E`
  so shell functions inherit the trap. Replacing the trap in the
  application overrides this handling. An explicit `exit` or interruption
  before end logging leaves an unfinished task, eligible for recovery
  with [arange](arange.md).
* If end logging fails, the job reports the error on standard error.
  An application failure retains its exit code. An otherwise successful
  job returns 1. Check the output before retrying unfinished tasks.

Help on the command is printed using the `--help` flag.
