# Logging for fun and profit

Often, it is useful to log information about the execution of individual
tasks.  This information can be used

* to monitor the progress of the array job in real time,
* to check which tasks completed, and whether that was successful, or
    whether some failure occurred, and
* to obtain statistics on the execution time of tasks, or the execution
    time per node that was running the job's tasks.

Most queue systems and schedulers will provide this information, but often
not in a convenient format.

`alog` is called at the start of a task, and at its end, and provides
centralized logging in a single file.  This requires a POSIX compliant
shared file system when the job is running on multiple compute nodes.

Again, consider the fragment of the job script:

```bash
#!/usr/bin/env -S bash -l
...
alpha=0.5
beta=-1.3
Rscript bootstrap.R "$alpha" "$beta"
...
```

(Note that `aenv` was not used here, which was done to stress the point
that `alog` and `aenv` are independent of one another, but obviously can
be combined.)

To enable logging, a call to `alog` is added as the first and the last
executable line of the job script, i.e.,

```bash
#!/usr/bin/env -S bash -l
...
alog --state start || exit 1
alpha=0.5
beta=-1.3
status=0
Rscript bootstrap.R "$alpha" "$beta" || status=$?
if ! alog --state end --exit "$status"; then
    echo "Could not log the task outcome" >&2
    if [ "$status" -eq 0 ]; then
        exit 1
    fi
fi
exit "$status"
```

Here `Rscript` determines the outcome. Zero means success. The
`--exit` argument records that outcome in the log. The final `exit`
also gives the scheduler the application status. A failed end write
turns an otherwise successful job into a failure. Check the output
before retrying a task with no recorded end.

The resulting log file is automatically created, and its name will be
`<job-name>.log<job-id>` where the job name and job identifier follow
the conventions of the queue system or scheduler used.

The log file will look like, e.g.,

```
1 started by r1i1n3 at 2016-09-02 11:47:45
2 started by r1i1n3 at 2016-09-02 11:47:45
3 started by r1i1n3 at 2016-09-02 11:47:46
2 failed by r1i1n3 at 2016-09-02 11:47:46: 1
3 completed by r1i1n3 at 2016-09-02 11:47:47
```

The format is `<task-id> <status> by <node-name> at <time-stamp>`, followed
by `: <exit-status>` for failed jobs.  For this particular example, task
1 didn't complete, 2 failed, and 3 completed successfully.

Use `--conf FILE` to override the site configuration. When recording the
end of a task with `--state end`, supply its exit status with `--exit`.

Help on the command is printed using the `--help` flag.
