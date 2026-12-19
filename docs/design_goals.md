# Design goals for atools

`atools` helps users add bookkeeping to an existing job array with small
changes to their job script. The scheduler allocates resources and starts
jobs. The user decides how to run the application and what counts as success.
The tools help connect inputs, task identifiers, results and retries.

Use these goals when proposing a feature or reviewing a pull request.

## Let users adopt one tool at a time

A user who already selects input files in a shell script should be able to
add logging and resume work without converting the inputs to CSV.
Conversely, someone who only wants to read a parameter set can use
[`aenv --id`](aenv.md) outside an array job.

Keep these combinations possible. For example, [`arange`](arange.md)
accepts an explicit task range as well as a data file. If you add a
convenience command that combines several operations, keep the individual
operations available and share their implementation so the results agree.

## Keep the job script in control

A task may involve staging files, running several programs and checking
the output. Only the script author knows which failures invalidate the
result. [`alog`](alog.md) lets the script report that decision through an
exit status.

Preserve the ability to write that logic directly in the script. Treat
output consumed by the shell as a public interface. For example, an
informational message on standard output can become part of the array
range passed to the scheduler. Send diagnostics to standard error.

## Preserve task identity across submissions

A task identifier should continue to refer to the same work when a user
resubmits part of an array. With CSV input, this assumes the data rows
stay in the same order. Renumbering the remaining rows would associate
old log entries with different inputs.

Consider the three tasks in the [example log](alog.md). Once the job has
stopped, `arange` should make the following choices given that log and the
original range of 1–3.

| Task | Recorded outcome | Resume by default | Resume with `--redo` |
| ---- | ---------------- | ----------------- | -------------------- |
| 1 | Started, no end recorded | Yes | Yes |
| 2 | Failed | No | Yes |
| 3 | Completed successfully | No | No |

Users can supply [logs from several submissions](faq.md). If a later run
completes task 2 successfully, supplying both logs should exclude it even
with `--redo`.

This example also tests a proposed way to group short tasks. If one
array job runs all three tasks, its single exit status cannot tell us
which tasks to retry. A grouping design should still produce the decisions
above, even if the user changes the group size when resuming.

## Keep deployment simple across clusters

`atools` should run with the system Python on both login and compute
nodes. Users should be able to load modules or activate a virtual
environment for their application without having to do either for
`atools`. Keep the Python tools within the standard library so that
users can choose their application's dependencies independently.

Base the [minimum Python version](install.md#requirements) on the system
images at the sites we support. Before raising it, check what is available
on both types of node. A newer interpreter used to build the documentation
does not change the runtime requirement.

Keep scheduler conventions such as environment variable names in the
[configuration](config.md). When a feature depends on a scheduler
capability, document that requirement and report unsupported requests
clearly. Existing workflows on other schedulers should keep working.

## Evaluate costs across the whole array

Count how often each operation runs. Reading a parameter file once at
submission and scanning it in every task can put very different loads on
a shared file system. For a change intended to improve throughput, compare
the number of job starts, file accesses and log writes for the same amount
of work. See [best practices](best_practices.md) for the user's perspective.

Grouping short tasks can amortize job startup costs. It also leaves more
work unfinished if a job reaches its walltime limit. Include a partially
completed job in the tests for any change that affects scheduling or
recovery.
