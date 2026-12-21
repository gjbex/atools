# Getting your parameters: `aenv`

The parameters for tasks can be stored in an CSV file, where the first
row is simply the names of the parameters, and each consecutive row
represents the values of these parameters for a specific experiment, i.e.,
computational task.

`aenv` will use the task identifier as an index into this CSV file, and
define environment variables with the appropriate values for that task.
As an example, consider the following PBS script:

```bash
#!/usr/bin/env -S bash -l
...
alpha=0.5
beta=-1.3
Rscript bootstrap.R $alpha $beta
...
```

However, this approach would lead to as many job scripts are there are
parameter instances, which is inconvenient to say the least.

This computation would have to be done for many values for `alpha` and
`beta`.  These values can be represented in an CSV file, `data.csv`:

```
alpha,beta
0.5,-1.3
0.5,-1.5
0.5,-1.9
0.6,-1.3
...
```

The job script can be modified to automatically define the appropriate
values for `alpha` and `beta` specific for the task.

```bash
#!/usr/bin/env -S bash -l
...
set -e
assignments=$(aenv --shell bash --data data.csv)
eval "$assignments"
Rscript bootstrap.R "$alpha" "$beta"
...
```

Here `set -e` stops the script if parameter loading or an export fails.
Only evaluate assignments from a trusted installation of `aenv`. Bash
process substitution in `source <(aenv ...)` can hide a failed lookup.

`aenv` will use the value of the task identifier to read the corresponding
row in the `data.csv` CSV file, and export the variables `alpha` and `beta`
with those values. Data rows are numbered from 1, excluding the header.
Both `--id` and the scheduler's task ID must be positive when used to
select a row.

Use shell variable names for column headers. Start with an ASCII letter
or underscore and use only ASCII letters, digits and underscores thereafter.
`aenv` quotes values for the selected shell so that a value such as
`$HOME` remains literal. Quote the variables when passing them to a program
to preserve spaces. If an input file fails validation, `aenv` emits no
assignments, including those from earlier files in the same invocation.

`aenv` has a number of options that can be useful in some situations.

1. `--sniff <characters>` sets the number of characters sampled for CSV
    dialect detection. Increase the default of 1024 for long records.
1. `--no_sniffer` : for data files with a single column, the sniffer
    gets confused, so it should be switched off.
1. `--id <id>`: used to specify your own line number in the CSV file to
    determine the variables' values.  This can be used in conjunction with
    a queue system or scheduler that `atools` doesn't currently support.
    This defaults to the task identifier as set by the queue system or
    scheduler.
1. `--shell bash|sh|tcsh|csh` overrides the configured shell. If the
    configuration omits the shell, `aenv` uses Bash.
1. `--conf <config-file>`: use the specified configuration file, rather
    than the default one.

Help on the command is printed using the `--help` flag.
