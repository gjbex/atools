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
Use `--shell` to override it. The bundled template uses Bash process
substitution when you supply `--data`. For other shells, supply a template
that uses the appropriate syntax for loading variables and logging the
exit status.

```bash
$ acreate --shell bash --conf site.conf jobscript.slurm --data data.csv > jobscript_atools.slurm
```

When you specify `--conf`, the generated script passes the absolute
configuration path to `aenv` and `alog`. Make sure compute nodes can read
that path. Custom templates supplied via `--tmpl` can use `{alog}` in place
of a hard-coded `alog` command to pass the same override.

Help on the command is printed using the `--help` flag.
