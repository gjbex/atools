# Implementation plan for the final atools 1.x release

**Status: proposed.** The release should prevent jobs from running with
missing parameters, return application failures to the scheduler and
protect scientific results when users repeat a reduction.

[configure.ac](configure.ac) currently targets **1.5.3**. Review the
compatibility changes against `atools-1.5.2` before choosing the tag.
Consider **1.6.0** if the changes warrant a minor release. Keep Python
3.9 and the standard library sufficient on login and compute nodes.

Keep the 1.x commands, log format and SQLite schema. Leave attempt IDs,
repeated-attempt analysis and redesigned interfaces to the
[2.0 proposal](RELEASE_2.0.md). Evaluate CSV indexing and compact ranges
separately.

Use one reviewable change per independent fix. Add a failing regression
test first, record the result after the fix and link the pull request
beside each completed item. Follow the [design goals](docs/design_goals.md)
and [contributing guide](CONTRIBUTING.md) throughout.

## Phase 1. Make generated jobs report failures correctly

**Release blocker.** In a simulated job, a missing CSV file produced an
error but the payload still ran and logged success. A payload consisting
of `false` logged failure but returned zero to the scheduler.

- [ ] Update [acreate](lib/acreate.py) and the [Bash template](tmpls/job_script.tmpl).
      Check the exit status of `aenv` before applying assignments.
      Bash's `source <(aenv ...)` hides the producer's exit status.
      Abort on parameter loading, assignment or start logging failure.
- [ ] Save the payload status before calling `alog --state end`. Pass
      that status to the logger and return it to the scheduler. If only
      end logging fails, return a nonzero status and diagnose the failure
      on standard error. Preserve the application's code if both fail.
- [ ] Update `test_job_and_retry` in the [CLI tests](test/cli_test.py),
      which currently accepts a zero job status after a failed payload.
      Cover multi-command payloads, explicit exits and Bash `set -e`.
      Preserve the script author's choice of what constitutes success.

Run the following checks with generated scripts using both source and
installed wrappers. Use disposable logs and a marker file to establish
whether the payload actually ran.

| Case | Payload runs | Log outcome | Job status |
| --- | --- | --- | --- |
| Normal completion | Yes | Completed | 0 |
| Final application command returns 7 | Yes | Failed with 7 | 7 |
| Missing CSV, malformed row or invalid task ID | No | No completion | Nonzero |
| Start logging fails | No | No completion | Nonzero |
| End logging fails after success | Yes | No recorded end | Nonzero |
| End logging fails after application failure 7 | Yes | No recorded end | 7 |
| Explicit exit 9 before end logging | Yes | Unfinished | 9 |

## Phase 2. Protect reduction inputs and outputs

**Release blocker.** Repeating a text or body reduction currently appends
the same data again. Both initializers use `touch`, which leaves existing
contents intact. Fix overlapping paths before introducing truncation.

- [ ] In [areduce](lib/areduce.py), validate the full input selection
      before initialization or deletion. Reject output aliases of any
      input, including a later task, a symbolic link or a hard link.
      Leave all files unchanged on validation failure.
- [ ] Make [text](reduce/empty_text) and [body](reduce/empty_body)
      reductions start with empty output. Verify that two runs on the
      same inputs produce byte-identical results in all three modes.
      Check CSV headers and body header and footer removal explicitly.
- [ ] Test a failure after at least one successful reduction, with and
      without `--rm_orig`. Avoid losing the only copy of earlier results
      on retry. For built-in modes, evaluate writing beside the destination,
      replacing it after success and deferring deletion until publication.
      Check temporary storage costs and cleanup on failure.
- [ ] Preserve the output path contract of custom scripts. Document
      which protections depend on the scripts themselves. Retest missing
      inputs, failed initialization and failed reducers with disposable
      files and a pre-existing output.

## Phase 3. Harden wrappers and reduction scripts

- [ ] Audit [command wrappers](bin/) and [reduction helpers](reduce/).
      Quote executable names, paths and redirections, forward arguments
      with `"$@"` and use `--` where supported. Fail clearly if the
      configured interpreter or its configuration cannot be loaded.
- [ ] Exercise spaces, quotes, wildcards, dollar signs and leading hyphens
      in filenames. Check interpreter and installation paths containing
      spaces where supported. Verify stdout, stderr and exit status.
- [ ] Review ShellCheck findings and consider adding it to
      [CI](.github/workflows/ci.yml). Keep it a development dependency.

## Phase 4. Verify compatibility, distribution and recovery

- [ ] Compare with 1.5.2. Review the Python 3.9 minimum, stricter input
      checks, literal shell quoting, corrected `aload --list_slaves`
      header and scheduler-visible exit codes. Confirm the release number
      before building the candidate.
- [ ] Run the CI Python matrix and the [coverage runner](test/run_coverage.py).
      Retain the independent 98% statement and 95% branch minimums.
      Exercise Bash, sh, csh and tcsh assignment handling separately.
- [ ] Run `make dist` in a clean configured checkout. Unpack the archive
      outside the checkout, configure it with Python 3.9 and install into
      a temporary prefix. Check for missing files and local settings.
      Run the checkout's tests with `ATOOLS_TEST_PREFIX` pointing to this
      installation. Exercise all six commands and all reduction modes.
- [ ] In separate disposable builds, verify `--with-batchsystem` for
      `slurm`, `torque`, `moab` and `sge` against the
      [configuration template](conf/atools.conf.m4). Check scheduler
      variables using simulated environments.
- [ ] Run the [three-task recovery example](docs/design_goals.md#preserve-task-identity-across-submissions)
      on Slurm. Confirm that interrupted task 1, failed task 2 and
      successful task 3 yield `1` by default and `1-2` with `--redo`.
      After only task 2 succeeds on retry, both modes must return `1`
      with both logs supplied. Compare scheduler statuses with the logs.
      Record live and simulated results separately.

## Phase 5. Document and prepare the release

- [ ] Update the [change log](docs/changes.md), which currently ends at
      1.4.2. Summarize changes since 1.5.2, compatibility decisions and
      the remaining one-attempt limitation of `aload`.
- [ ] Synchronize command help, guides and [examples](examples/).
      Explain how to regenerate existing job scripts, how to handle
      failed jobs in scheduler dependencies and how to rerun reductions
      safely. Build the documentation with `mkdocs build --strict`.
- [ ] Align the version in Autotools, the archive, release notes and
      proposed tag. Repeat archive checks if release files change.
      Record the tested revision, environments and unresolved limitations.
- [ ] Preserve access to the final 1.x documentation and decide how to
      maintain a 1.x branch after 2.0 development begins.
