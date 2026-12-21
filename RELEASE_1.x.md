# Implementation plan for the final atools 1.x release

**Status: phases 1–3 complete.** Phase 4 passed locally apart from live
Slurm verification, which remains pending. The [release candidate](configure.ac)
is **1.6.0**. The compatibility changes since `atools-1.5.2` warrant a
minor release. Python 3.9 and the standard library remain sufficient on
login and compute nodes.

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

- [x] Compared the candidate with `atools-1.5.2` and selected **1.6.0**.
      The upgrade checks below apply to existing installations and scripts.
- [x] Ran the CI matrix locally with strict warnings. All 122 tests
      passed on each of Python 3.9.25, 3.10.12, 3.11.16, 3.12.8, 3.13.1,
      3.14.8 and 3.15.3. Bash, sh, csh and tcsh assignment tests ran on
      every version. The Python 3.11 [coverage run](test/run_coverage.py)
      passed both thresholds with 772/772 statements (100%, minimum 98%)
      and 171/172 branches (99.4%, minimum 95%).
- [x] Built `atools-1.6.0.tar.gz` with `make dist` in a clean temporary
      copy of `bd5f3f8` plus the phase 4 changes. Verified the license,
      configuration template and runtime files. The archive excludes
      generated site settings and the builder's interpreter path.
      All 122 tests passed against an unpacked Python 3.9 installation
      using `ATOOLS_TEST_PREFIX`, including all commands and reduction modes.
- [x] The [distribution checks](test/check_distribution.py) configured
      and installed four separate archive copies for Slurm, Torque, Moab
      and SGE. Each installed configuration matched the
      [template](conf/atools.conf.m4). With only the corresponding
      scheduler variables supplied, a generated job selected row 2 and
      logged its start and completion in the expected submission directory.
- [ ] Run the [three-task recovery example](docs/design_goals.md#preserve-task-identity-across-submissions)
      on Slurm. Confirm that interrupted task 1, failed task 2 and
      successful task 3 yield `1` by default and `1-2` with `--redo`.
      After only task 2 succeeds on retry, both modes must return `1`
      with both logs supplied. Compare scheduler statuses with the logs.
      Record live and simulated results separately.

### Compatibility review against 1.5.2

| Change in 1.6.0 | Upgrade check |
| --- | --- |
| The 1.5.2 guide advertised Python 2.7 or later. Configuration now requires Python 3.9 or later. | Verify the same interpreter path on login and compute nodes. |
| `aenv` rejects nonpositive CSV IDs, malformed rows and invalid shell variable names. | Check one-based IDs, column counts and headers before submitting. |
| Shell assignments preserve literal CSV values. | Move any intentional variable expansion into the job script. |
| The second `aload --list_slaves` column changed from `count` to `task ID`. | Update CSV readers that select columns by name. |
| Generated jobs propagate application failures to the scheduler. | Regenerate scripts and review dependencies that require successful completion. |
| Built-in reductions replace prior results and delay input deletion. | Allow temporary space and review workflows that relied on appending. |

### Distribution and recovery evidence

The original archive included local configuration but omitted
`conf/atools.conf.m4`. Its `configure` reported success after M4 failed
and produced a zero-byte configuration. The corrected archive includes
the template. The [installation job](.github/workflows/ci.yml) now runs
the [archive checks](CONTRIBUTING.md#check-the-source-distribution),
including a negative test that removes the template from a disposable copy.

**Simulated Slurm.** The installed [job and retry test](test/cli_test.py)
observed script statuses 9, 1 and 0 for tasks 1–3. The log showed a start
without an end, a failure with code 1 and a completion, respectively.
`arange` printed `1` by default and `1-2` with `--redo`. Retrying only
task 2 returned 0. With both logs, each mode printed `1`.

**Live Slurm.** Pending. The local WSL environment had no Slurm client
or cluster configuration. No jobs were submitted and scheduler accounting
has not been compared with the logs.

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
