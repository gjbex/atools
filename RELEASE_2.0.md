# atools 2.0 design proposal and release plan

**Status: draft for review.** The interfaces below are proposed for a
breaking release. The [current commands](docs/alog.md) still use the
original log format.

A user who retries a failed task can give `arange` both submission logs
to decide what remains. Today, [`aload`](docs/aload.md) rejects the second
start or end for that task with status 33. Analysing submissions separately
makes it difficult to tell how much time went into obtaining each result.

Give each execution a unique identifier when it starts. Keep every attempt
and let the user choose which ones to analyse. By default, count distinct
tasks, show their attempt history and compute timings over **all finished
attempts**, including failures.

## What 2.0 must preserve from 1.x

The [final 1.x plan](RELEASE_1.x.md) addresses three observed failures.
A generated job ran with missing CSV data and logged success. Another
logged an application failure but returned zero to the scheduler. Running
the same text or body reduction twice duplicated the output.

Carry the fixes and regression tests into 2.0. If development branches
diverge before the fixes land, track the corresponding changes on both
branches. Treat the following behaviours as release criteria.

| Area | Acceptance check for 2.0 |
| --- | --- |
| Parameter loading | Missing files, malformed rows, invalid task IDs and failed assignments prevent payload execution and successful completion records. |
| Job status | A payload returning 7 produces an end event with exit code 7 and returns 7 to the scheduler when logging succeeds. |
| Reduction | Repeating a built-in reduction with unchanged inputs produces byte-identical output, including a single CSV header. |
| File protection | Reject output aliases of any input before modifying files, including symbolic links, hard links and inputs selected late in the range. |
| Shell interfaces | Preserve literal values, argument boundaries, diagnostics on stderr and command exit codes through installed wrappers. |

Keep reduction independent of the attempt database. A UUID identifies a
logged execution but cannot establish which output file contains a valid
scientific result. Users still choose the inputs to `areduce`. Retain the
1.x tests for a mid-run failure with and without `--rm_orig`, including
a retry that must preserve the only copy of earlier results. Document
the limits of protection when custom reducers manage their own output.

## What counts as a retry?

| Term | Meaning |
| --- | --- |
| Workload | One experiment, possibly spread over several submissions. |
| Submission | One scheduler job array, identified by its job ID. |
| Task | One logical unit of work with a stable numeric ID in the workload. |
| Attempt | One execution of a task, including a restart in the same submission. |

Users group a workload by supplying its logs together or importing them
into one database. Keep one database per workload. Combining unrelated
arrays that reuse task IDs would merge their task histories. As in the
[design goals](docs/design_goals.md), CSV rows must retain their order.

Consider the three tasks in the recovery example. The durations below
are illustrative. The user resubmits both remaining tasks with `--redo`.

| Submission | Task | Attempt | Outcome | Duration (s) |
| --- | ---: | --- | --- | ---: |
| 10493 | 1 | A | No end recorded | unknown |
| 10493 | 2 | B | Failed | 1 |
| 10493 | 3 | C | Successful | 8 |
| 10521 | 1 | D | Successful | 5 |
| 10521 | 2 | E | Successful | 61 |

The letters abbreviate attempt IDs. The two logs describe **three tasks,
five attempts and four measured durations**. The first attempt of task 1
remains unfinished in the log even after its retry succeeds.

## Record identity at the source

The [existing log format](lib/vsc/atools/log_parser.py) cannot reliably
pair an end with one of two starts on the same host. Even a more precise
timestamp cannot resolve overlapping executions. A scheduler job ID and
task ID can recur on requeue. A sequential counter would require reading
or coordinating shared state at every start.

Have `alog start` generate a UUID with Python's `uuid.uuid4()`, append
the start event under the existing file lock and print only the UUID to
standard output after the write succeeds. Pass that UUID to `alog end`.
Keep diagnostics on standard error. Each fresh execution calls `alog start`
again. Neither command needs to scan the log or open a shared database.

### Job script contract

When generating a job with `--data`, check that `aenv` succeeded before
applying its assignments, and check that assignment succeeded before
starting the attempt. Bash process substitution in `source <(aenv ...)`
can hide the producer's failure. A failed setup before `alog start` leaves
no attempt in the log. On a first submission the task remains eligible
for recovery, and `aload` cannot count it among observed tasks.

The proposed Bash fragment runs inside a configured array task after
any parameter setup has succeeded.

```bash
attempt_id=$(alog start) || exit 1
status=0
./simulation || status=$?
if ! alog end --attempt "$attempt_id" --exit "$status"; then
    echo "Could not record the outcome of $attempt_id" >&2
    if [ "$status" -eq 0 ]; then
        exit 1
    fi
fi
exit "$status"
```

In this example, a failed start prevents untracked work. A failed end
write turns an otherwise successful job into a scheduler-visible failure.
An application failure retains its own exit code even if logging fails.
Use these defaults in `acreate`. Authors of manual scripts still decide
what constitutes success, including any checks on output files. A kill
or early exit can leave a start without an end. Never invent an exit code
for it. Retrying such a task may repeat work that produced valid output.

Retain the [configured scheduler variables](docs/config.md), shared
per-submission log, locked append and two logger invocations. Keep
`alog` usable without CSV input, `acreate` or `aload`.

### Versioned event format

Prefer UTF-8 JSON Lines, one complete object per line. Named fields allow
optional extensions and Python provides a standard-library parser. TSV is
smaller and convenient for shell tools, but needs fixed column and escaping
rules. Compare both before freezing the format.

These are the two proposed records for attempt E.

```jsonl
{"version":2,"event":"start","task_id":2,"attempt_id":"d6918a29-dccb-4723-bb57-789db4151712","job_id":"10521","host":"node02","timestamp":"2026-01-15T10:00:00.123456Z"}
{"version":2,"event":"end","task_id":2,"attempt_id":"d6918a29-dccb-4723-bb57-789db4151712","job_id":"10521","host":"node02","timestamp":"2026-01-15T10:01:01.123456Z","exit_code":0}
```

Both events carry the task ID, UUID, scheduler job ID as a string, host
and UTC timestamp with microsecond precision. Only an end carries an
integer exit code. Zero means success. Validate required fields, types
and version in a shared parser. Name the file and line in diagnostics
for malformed records and unsupported versions.

## Import attempts into SQLite

Use one row per attempt in `aload`, in memory by default or persisted
with `--db`. Exact pairing by UUID removes the need to store and sort
all raw events to reconstruct a history. Keep the original logs for audit.

```sql
CREATE TABLE attempts (
    attempt_id TEXT PRIMARY KEY NOT NULL,
    task_id    INTEGER NOT NULL,
    job_id     TEXT NOT NULL,
    start_host TEXT,
    end_host   TEXT,
    start_us   INTEGER,
    end_us     INTEGER,
    exit_code  INTEGER
);
CREATE INDEX attempts_task ON attempts (task_id);
CREATE INDEX attempts_job ON attempts (job_id);
CREATE INDEX attempts_node ON attempts (start_host);
```

Store times as integer microseconds since the Unix epoch. An absent
event leaves its columns NULL. Stream events in file order and apply
these rules in a transaction per log file.

| Incoming event | Action |
| --- | --- |
| First event for a UUID | Insert the available fields, even if the end arrives first. |
| Matching counterpart | Fill in the missing fields. |
| Identical replay | Leave the row unchanged. |
| Different task or job for the same UUID, or conflicting replay | Diagnose the conflict and roll back this file. |

Previously committed files survive a failed import. Reimporting a growing
log picks up new events without double counting. It still rereads the file.
Test both orders of split logs and concurrent attempts on the same host.
Never pair events solely because task IDs or timestamps agree.

## Analyse the workload with `aload`

| Proposed option | Choices | Default |
| --- | --- | --- |
| `--report` | `summary`, `tasks`, `attempts`, `nodes` | `summary` |
| `--status` | `all`, `successful`, `failed`, `unfinished` | `all` |
| `--attempts` | `all`, `first`, `last` | `all` |
| `--format` | `text`, `csv`, `json` | `text` |
| `--log` | One or more logs | No new imports |
| `--db` | SQLite file | In memory |

Apply the status filter first. Then select attempts per task in start
time order, breaking ties by UUID for reproducible output. A tie-breaker
cannot establish the actual execution order. Exclude records missing a
start from `first` and `last` and report how many were excluded.
Thus `--attempts last --status successful` selects the last success even
if a later execution failed. With no status filter, the last attempt
may still be running.

An end establishes success or failure even if its start is missing.
A start without an end is unfinished. Report missing starts separately.
Only a matched pair with a nonnegative duration contributes to timing
statistics. Accept zero seconds. Flag reversed timestamps, which may
indicate clock skew. Show missing durations as unavailable, never zero.

### Choose the report for the question

* **Summary** counts distinct tasks, retried tasks and attempts by outcome.
  Classify a task with any selected success as successful, otherwise as
  failed if it has a selected failure, otherwise as unfinished. Show the
  timing sample size, minimum, maximum, mean and total in seconds, plus
  totals by outcome. Omit undefined statistics for an empty sample.
* **Tasks** gives one row per task with counts by outcome and cumulative
  measured seconds. This exposes expensive retries without giving a
  frequently retried task several rows.
* **Attempts** gives one row per execution with its UUID, task, job,
  hosts, timestamps, exit code and duration. Keep the UUID when filtering.
* **Nodes** groups timings by start host, so a retry on another node
  contributes to the node that ran it. Report missing starts separately.
  Use the term *node* consistently in place of *slave*.

Counts describe the selection. Including all attempts weights frequently
retried tasks more heavily in the mean. Selecting only successes hides
the cost of failures. Summed durations measure recorded execution time.
Concurrent attempts overlap, unfinished work has unknown duration and the
log lacks resource allocations. Do not interpret the sum as array elapsed
time, CPU-hours or GPU-hours.

### Worked example

For the two illustrative submission logs above, the proposed commands are

```bash
aload --db experiment.db --log simulation.log10493 simulation.log10521
aload --db experiment.db --report tasks
aload --db experiment.db --attempts last --status successful
aload --db experiment.db --report attempts --status failed --format csv
aload --db experiment.db --report nodes --format json
```

The default summary should show two retried tasks, three successful
attempts, one failure and one unfinished attempt. The four measured
attempts total 75 seconds and average 18.75 seconds. Task 2 accounts for
62 seconds, including its failed second of work. Selecting the last
success per task gives three durations totalling 74 seconds.

## Keep recovery independent

`arange` should stream the shared event format and retain sets of task
IDs without SQLite or per-attempt reconstruction. A successful end in
any submission removes that task from the retry set, even after a later
failure. Failed tasks without a success require `--redo`. Tasks with no
end remain eligible in either mode.

| Logs supplied for tasks 1–3 | Default range | With `--redo` |
| --- | --- | --- |
| Submission 10493 | `1` | `1-2` |
| Both submissions, in either order | Empty | Empty |

## Upgrade boundary

Version the SQLite schema independently of the event format. Reject
legacy databases without modifying them. Rebuild a new database from
2.0 logs. Keep 1.x available for historical analysis and finish active
1.x workloads with their original tools. Mixing log versions or appending
2.0 events to a 1.x log is unsupported. Regenerate job scripts from their
original payloads or update manual logging calls before submitting.

Replace `alog --state start` and `alog --state end` with the paired calls
above. Replace `aload --no_failed` with `--status successful` and `--csv`
with `--format csv`. Scripts using `--list_tasks` or `--list_slaves` should
use `--report attempts` for individual timings or `--report nodes` for
aggregates. Update column names and direct SQL queries for the new schema.
No automatic conversion is planned. Historical logs cannot always supply
unambiguous attempt IDs.

## Phased implementation plan

Keep the phases independently reviewable. Ship the new writers and
readers together. Follow the [contributing guide](CONTRIBUTING.md) for
tests, installation and documentation checks throughout.

1. **Agree on the event contract.** Create fixtures for the worked
   example, overlapping attempts, requeues, missing events and conflicts.
   Compare JSON Lines and TSV on identical histories. Record bytes per
   million attempts, concurrent append throughput and streaming read time
   and peak memory. Record Python version, filesystem, writer count and
   repetitions. Freeze the format after reviewing the measurements.
2. **Implement shared parsing and recovery.** Add validated event
   serialization and streaming reads in `lib/vsc/atools/`. Update
   `arange` and test both rows of the recovery table, a success followed
   by failure, malformed records and execution without SQLite.
3. **Update logging and generated scripts.** Implement `alog start` and
   `alog end`, update `acreate` and the job template. With simulated
   scheduler variables, verify distinct UUIDs on requeue, matching
   pairs, concurrent complete lines, logging failures, application exit
   codes and interruption. Exercise manual scripts and generated jobs.
   Adapt the [1.x job tests](RELEASE_1.x.md#phase-1-make-generated-jobs-report-failures-correctly)
   to check both the scheduler status and the events for each UUID.
   Use a payload marker to detect unintended execution. Check that a
   failed end write preserves a nonzero application status and that
   an early exit leaves a recoverable start without a fabricated end.
4. **Implement persistent attempt storage.** Add schema checks, atomic
   imports and conflict diagnostics. Verify that reversed imports,
   repeated imports and a growing file converge on the same rows. Check
   rollback and prove that incompatible databases remain untouched.
5. **Implement reports and filters.** Verify the worked totals, filter
   order, ties, missing starts, clock anomalies and empty selections.
   Check text, CSV and JSON output, including retries on different nodes.
   Benchmark import, reimport, query time, peak memory and database size
   on the phase 1 histories. Retain indexes justified by the measurements.
6. **Validate and release together.** Update help, examples, migration
   instructions, configuration guidance and packaging. Run the Python
   matrix, independent 98% statement and 95% branch checks and strict
   documentation build. Install from the unpacked `make dist` archive
   into a clean prefix. Run the wrapper, shell and reduction checks above
   against that installation. Verify the generated Slurm, Torque, Moab
   and SGE configurations with simulated environments. On Slurm, repeat
   concurrent logging and the worked recovery example on shared storage.
   Compare scheduler exit codes, log records, retry selections and
   `aload` totals. Record the tested revision and report simulated and
   live results separately before release.

Keep Python 3.9 and the standard library sufficient at runtime. Defer
explicit workload IDs, legacy conversion, incremental file offsets,
percentiles and scheduler resource accounting to separate decisions.
