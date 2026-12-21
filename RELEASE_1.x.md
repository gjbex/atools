# Implementation plan for the final atools 1.x release

**Status: phases 1–3 complete.** The release should prevent jobs from
running with missing parameters, return application failures to the
scheduler and protect results when users repeat a reduction.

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

**Resolved.** Before the fix, a missing CSV file produced an
error but the payload still ran and logged success. A payload consisting
of `false` logged failure but returned zero to the scheduler.

- [x] [acreate](lib/acreate.py) checks `aenv` before applying assignments.
      The [Bash template](tmpls/job_script.tmpl) stops before the payload
      if parameter loading, any export or start logging fails.
- [x] The generated job passes the payload status to `alog --state end`
      and returns it to the scheduler. End logging errors go to standard
      error and change a successful status to 1. Application failures
      retain their own status even if logging also fails.
- [x] The [CLI tests](test/cli_test.py) check the job status alongside
      log events and recovery selections. They cover multi-command
      payloads, explicit exits, Bash `set -e` and literal CSV values.
      [Regenerate existing scripts](docs/acreate.md#job-failures) to
      pick up the corrected template.

The following checks passed with source and installed wrappers using
disposable logs, payload markers and simulated scheduler variables.

| Case | Payload runs | Log outcome | Job status |
| --- | --- | --- | --- |
| Normal completion | Yes | Completed | 0 |
| Final application command returns 7 | Yes | Failed with 7 | 7 |
| Missing CSV, malformed row or invalid task ID | No | No completion | Nonzero |
| Start logging fails | No | No completion | Nonzero |
| End logging fails after success | Yes | No recorded end | Nonzero |
| End logging fails after application failure 7 | Yes | No recorded end | 7 |
| Explicit exit 9 before end logging | Yes | Unfinished | 9 |

The initial regression run exposed nine failures against `7cb8ebe`.
After the fixes, all 113 tests passed on Python 3.9.25, 3.11.16 and
3.14.8 and against a temporary Python 3.9.25 installation. The installed
`arange -t 1-3` printed `1-3`. The Python 3.11 coverage run measured
726 of 726 statements and 152 of 152 branches. Ruff, mypy and the strict
MkDocs build passed. Live Slurm verification remains in phase 4.

## Phase 2. Protect reduction inputs and outputs

**Resolved.** Against `64f6e3d`, the [CLI tests](test/cli_test.py)
reproduced duplicate text and body output, initialization despite
overlapping paths, partial writes and premature deletion of inputs.

- [x] [areduce](lib/areduce.py) checks the full selection before running
      scripts. It rejects direct, symbolic and hard link aliases, including
      later tasks and missing paths that would become inputs on retry.
- [x] [Text](reduce/empty_text) and [body](reduce/empty_body) initializers
      truncate their output. Two runs produced byte-identical results in
      every built-in mode, with one CSV header and the requested body lines.
- [x] Built-in modes publish a temporary result by renaming it beside
      the destination. Tests confirmed cleanup after a partial second
      write and [failed replacement](test/command_test.py). Retrying
      worked with and without `--rm_orig`. A separate storage check
      observed a 2 MiB staged result alongside the 1 MiB prior output
      and both inputs. Replacement preserved the output symlink.
- [x] Custom scripts receive the original output argument. Input deletion
      waits for complete success in all modes. Tests covered missing files,
      failed initialization and a later custom failure. The
      [guide](docs/areduce.md#repeating-a-reduction-safely) explains partial
      custom output, space requirements and deletion failures.

All 119 tests passed on Python 3.9.25, 3.11.16 and 3.14.8 and against a
temporary Python 3.9.25 installation with simulated scheduler variables.
The [coverage runner](test/run_coverage.py) now includes the body reducer
and measured 772 of 772 statements and 171 of 172 branches. The untested
branch skips the body reducer's main block on import. Ruff, mypy and
the strict MkDocs build passed.

## Phase 3. Harden wrappers and reduction scripts

- [x] The six [command wrappers](bin/) and [body reducer](reduce/reduce_body)
      resolve their own installation paths and use a [shared Bash
      helper](lib/atools.sh) to validate the configured interpreter.
      Missing or invalid settings fail before Python starts, even if the
      environment supplies `PYTHON`. The wrappers quote paths, preserve
      argument boundaries and propagate exit codes. Automake installs
      only the named reduction scripts as executables.
- [x] The [wrapper tests](test/cli_test.py) check stdout, stderr and exit
      status, including a dependency directory override and missing or
      broken configuration. All three reduction modes handle filenames
      containing spaces, quotes, wildcards, dollar signs and leading
      hyphens. The installation job uses spaces in both the interpreter
      path and installation prefix.
- [x] Resolved ShellCheck findings for unquoted expansions and dynamic
      sourcing. The [CI quality job](.github/workflows/ci.yml) runs
      [ShellCheck](CONTRIBUTING.md#automated-checks) on wrappers, helpers
      and the test runner. Installed commands do not require ShellCheck.

The new tests reproduced 17 failures against `b9154eb`. All 122 tests
then passed with simulated scheduler variables on Python 3.9.25, 3.11.16
and 3.14.8 and against a temporary Python 3.9.25 installation. The
installed `arange -t 1-3` printed `1-3`. Python coverage remained at
772 of 772 statements and 171 of 172 branches. ShellCheck 0.8.0,
actionlint, Ruff, mypy and the strict MkDocs build passed locally.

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
