# Refactoring atools for Python 3.9

The aim is to make the six commands easier to test and maintain while
keeping existing job scripts working. The five original phases, automated
checks and coverage plan are complete. Track the remaining correctness
fixes and release checks in the [final 1.x implementation plan](RELEASE_1.x.md).
The [separate proposals](#decisions-for-separate-proposals) cover future
design work.

Split a section into smaller changes when the fixes can be reviewed and
reverted independently. Tick each item as it lands and link the relevant
pull request beside it.

The review baseline is commit `fb9b504`. All 36 unit tests passed on
Python 3.9.25, including the SQLite timestamp regression test. The tests
did not exercise several command-line failure modes listed below.

## Constraints for every change

* Follow the [design goals](docs/design_goals.md) and
  [coding standards](AGENTS.md). Keep Python 3.9 and the standard library
  sufficient on login and compute nodes.
* Preserve the independent commands, Bash wrappers, Autotools installation
  and scheduler configuration. Keep existing options, exit codes, log
  formats and shell-consumed output stable. Document intentional changes
  in the pull request that fixes the behaviour.
* Preserve task IDs across submissions. Check recovery against the
  [three-task example](docs/design_goals.md#preserve-task-identity-across-submissions)
  and a subsequent successful retry.
* Follow the [contributing guide](CONTRIBUTING.md) for installation and
  documentation checks. Include new modules in the appropriate
  `Makefile.am` and test the installed commands whenever files move.

Run the suite from the repository root on Python 3.9 and a current Python
release. Use the corresponding interpreter for `python3` in each run.

```bash
(
    cd test || exit 1
    PYTHONPATH=../lib python3 -W error::DeprecationWarning \
        -m unittest discover -v -p '*_test.py'
)
```

## 1. Protect the command interfaces

- [x] Add subprocess tests for `acreate`, `aenv`, `alog`, `arange`, `aload`
      and `areduce`. Use temporary files and simulated scheduler variables.
      Check exit status, standard output, standard error and generated files.
- [x] Exercise an end-to-end job with successful, failed and interrupted
      tasks. Verify the exact IDs returned with and without `--redo` when
      supplying logs from multiple submissions.
- [x] Cover explicit task ranges without CSV input, single-column CSV files,
      multiple data files and absent or malformed configuration.

**Done when** contributors can run these tests without access to a cluster.
Tests marked with `@known_defect` report expected failures. An unexpected
success fails the suite. To see the full failures, run from the project root

```bash
(
    cd test || exit 1
    ATOOLS_STRICT_TESTS=1 PYTHONPATH=../lib python3 -m unittest discover \
        -v -p '*_test.py'
)
```

In strict mode, check that each failure has the expected cause. Remove the
decorator from each test when its fix lands.

## 2. Fix observable failures

Treat these as independent fixes. Agree on the expected outcome for each
case before changing user-visible behaviour.

- [x] [areduce](lib/areduce.py) reports an error when all inputs are
      missing and leaves the output untouched. With `--rm_orig`,
      remove only files successfully reduced. Test missing inputs and a
      failing reducer using disposable files.
- [x] [aenv](lib/aenv.py) distinguishes an absent ID from an invalid
      one and validates one-based CSV row
      numbers even when a scheduler ID is available.
- [x] Report a missing configuration file by name without a traceback.
- [x] Preserve literal CSV values in [shell assignments](lib/vsc/shell.py).
      Validate variable names and test round trips for spaces, quotes,
      dollar signs and backslashes in each supported shell. Preserve the
      intentional `PATH` expansion in [acreate](lib/acreate.py).
- [x] [aload](lib/aload.py) reports when no timing statistics are
      available. Cover empty logs, unfinished jobs and
      `--no_failed` excluding all results.
- [x] [LogAnalyzer.reset()](lib/vsc/atools/work_analysis.py) clears
      both tables in a transaction. Use fixed statements for the known
      tables and verify that the database can be reused after a reset.

**Done when** each regression test fails on the original code and passes
with its fix. Verify diagnostics and exit codes as well as successful
results. Keep repeated task attempts for the separate design decision below.

## 3. Make task range formatting scale

- [x] Replace repeated `pop(0)` calls in
      [set2int_ranges()](lib/vsc/atools/int_ranges.py) with one forward
      pass over the sorted IDs. Extract formatting of a single interval.
- [x] Compare exact output for empty, singleton, contiguous and sparse
      sets. Check that parsing the formatted result recovers each nonempty
      input set. Both versions matched on all 4,096 subsets of IDs
      0 through 11.
- [x] Time formatting alone before and after the change on the same host.
      Build the input sets outside the timed region. Record the Python
      version, input sizes and repetitions.

Doubling the contiguous input from 40,000 to 80,000 IDs increased the
original time by 3.98× and the new time by 2.05×. The scan is now linear
after sorting. Sorting still takes up to O(n log n) time and the sorted
list uses O(n) space, where n is the number of IDs.

### Formatter benchmark

[The benchmark](test/benchmark_ranges.py) compares the original formatter
at commit `51e37a8` with the working copy. It checks exact output and
nonempty round trips before timing. Each call sorts an existing set,
groups the IDs and builds the output string. Input creation, parsing,
process startup and I/O are excluded. Both inputs start at 1. Contiguous
IDs increase by 1 and sparse IDs by 2, so every sparse ID is a singleton.

| Input | IDs | Original (ms) | New (ms) | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Contiguous | 10,000 | 5.228 ± 0.175 | 0.405 ± 0.037 | 12.9× |
| Contiguous | 20,000 | 21.306 ± 0.909 | 0.846 ± 0.035 | 25.2× |
| Contiguous | 40,000 | 79.608 ± 1.261 | 1.550 ± 0.070 | 51.4× |
| Contiguous | 80,000 | 316.846 ± 3.284 | 3.184 ± 0.135 | 99.5× |
| Sparse | 10,000 | 6.557 ± 0.068 | 2.227 ± 0.116 | 2.9× |
| Sparse | 20,000 | 23.620 ± 0.305 | 4.683 ± 0.086 | 5.0× |
| Sparse | 40,000 | 86.838 ± 1.472 | 9.201 ± 0.164 | 9.4× |
| Sparse | 80,000 | 330.661 ± 3.520 | 19.389 ± 0.909 | 17.1× |

Times are the mean ± sample standard deviation of ten per-call timings.
Speedup is the original mean divided by the new mean. After one warmup
per implementation, the script alternates execution order and batches
short calls to target 20 ms per sample. These local results are for
comparison only. CI should test correctness without timing thresholds.

The run used CPython 3.9.25 under WSL2 on an Intel Core i7-11800H
(8 cores, 16 logical CPUs), with one process pinned to logical CPU 2.
To repeat from the repository root with the same interpreter on `PATH`,
use an available CPU in the `taskset` command.

```bash
baseline=$(mktemp) &&
git show 51e37a8:lib/vsc/atools/int_ranges.py > "$baseline" &&
PYTHONPATH=lib taskset -c 2 python3 -B test/benchmark_ranges.py "$baseline" --repeats 10
```

## 4. Modernize the shared library

- [x] Annotate public functions in [the shared library](lib/vsc/atools/)
      and [shell helpers](lib/vsc/shell.py) using Python 3.9 syntax.
- [x] Consolidate application errors under `ArrayToolsError`. Preserve error
      numbers and chain underlying exceptions. Commands report diagnostics
      on standard error and return the corresponding exit codes.
- [x] Make [LogEvent](lib/vsc/atools/log_parser.py) a frozen dataclass.
      The constructor accepts both legacy timestamp strings and `datetime`
      objects. Tests check exact serialization against the log fixtures.
- [x] Return [TaskStatus](lib/vsc/atools/work_analysis.py) from
      `compute_items_todo()`. Named fields retain the original unpacking
      order of `todo, completed, failed`.
- [x] Separate [SQLite statistics](lib/vsc/atools/log_analysis.py) from
      task selection. Use `with LogAnalyzer(...) as analyzer:` to close the
      database on both success and failure. The original imports from
      `work_analysis` still work.

`arange` uses `LogParser.iter_events()` to process each open log in file
order. It retains task ID sets without buffering and sorting the entire
event history. `parse()` and `parse_file()` still return chronological
lists, preserving input order for equal timestamps. Regression tests
cover logs supplied in either order and running `arange` without SQLite.

## 5. Simplify the command implementations

- [x] Load [configuration](lib/vsc/atools/config.py) once per invocation
      when needed. Centralize default paths, validation and overrides.
      Keep scheduler environment variable names in the configuration.
- [x] Share [CSV detection and iteration](lib/vsc/atools/data.py) between
      `aenv` and `arange`. Preserve `--sniff`, `--no_sniffer`, one-based
      record numbers and the shortest input file rule. Stop reading as
      soon as `aenv` finds the requested record.
- [x] Give each command a `create_parser()`, `run(options)` and
      `main(argv=None)`. The [CLI helper](lib/vsc/atools/cli.py) translates
      parser exits and command errors into return codes for `main()`.
- [x] Run [direct tests](test/command_test.py) alongside the
      [command interface tests](test/cli_test.py). The latter also run
      against a [temporary installation](CONTRIBUTING.md#check-an-installation)
      using `ATOOLS_TEST_PREFIX`.

## Automated checks

The [GitHub Actions workflow](.github/workflows/ci.yml) keeps development
tools separate from runtime dependencies.

- [x] Run `unittest` in GitHub Actions on Python 3.9 through 3.15. Include
      an installation check at the minimum version and a strict MkDocs build
      in the documentation environment.
- [x] Check imports and common errors with Ruff and run mypy on the
      commands and shared library. Both target Python 3.9. Use coverage.py
      to [identify untested lines](CONTRIBUTING.md#automated-checks) and
      enforce the [coverage thresholds](#ci-coverage-thresholds).

## Improve test coverage

At commit `1e117b9`, all 84 tests passed. The [CI coverage job](https://github.com/gjbex/atools/actions/runs/50624537222/job/156209422910)
measured only the test process. A local Python 3.11 experiment also
measured the commands launched by the [CLI tests](test/cli_test.py).
This accounted for 51 of the 89 statements reported as missing in CI
without adding any tests.

| Scope | Statements covered | Branches covered |
| --- | --- | --- |
| CI test process | 637 of 726 (87.7%) | Not measured |
| Local run including command subprocesses | 688 of 726 (94.8%) | 136 of 152 (89.5%) |

### High priority

- [x] **1. Measure subprocesses and branches.** The optional
      [coverage runner](test/run_coverage.py) combines per-process data
      and maps temporary copies of `lib/` back to the checkout. The command
      testing `arange` without SQLite runs uninstrumented. CI publishes
      [HTML and JSON reports](CONTRIBUTING.md#automated-checks) and keeps
      the README badge based on statement coverage alone.
- [x] **2. Check task selection and recovery.** The [command tests](test/command_test.py)
      cover all summary listing combinations and standalone `--list_completed`.
      With task 1 completed, 2 failed and 3 pending, `arange` returns `3`
      by default and `2-3` with `--redo`. After task 2 succeeds, both modes
      return `3`. Only `--redo` still reports the earlier failure. The tests
      also check that `-t` intersects the IDs available in the shortest CSV
      input regardless of file order.
- [x] **3. Validate site configuration.** The [configuration tests](test/config_test.py)
      use temporary files to check missing sections and options, empty
      values and unsupported shells. They verify `ConfigFileError`, the
      source path in diagnostics and exit status 51 from `aenv`. They
      also cover shell overrides, the legacy `get_default_shell()` query
      and the Bash fallback when a site omits the shell setting.
- [x] **4. Check per-node timing reports.** The [CLI tests](test/cli_test.py)
      check `aload --list_slaves` with [multiple nodes](test/data/test_multinode.log),
      both output formats, `--no_failed` and an empty selection. They
      verify durations and ordering by node and numeric task ID. Both
      formats now label the second column `task ID`. The [aload guide](docs/aload.md)
      explains the change for scripts that read CSV headers.
- [x] **5. Protect reduction inputs.** The [CLI tests](test/cli_test.py)
      verify that `areduce` preserves inputs and prior output when given
      only one custom script, unmatched quotes or invalid file patterns.
      With `--rm_orig`, a failed initializer leaves all inputs intact and
      stops the reducer from running. With `--quiet`, missing files produce
      no warnings, but an entirely missing input set still causes an error.

### Diagnostics and cleanup

- [x] **6. Check diagnostics and shell output.** The [CLI tests](test/cli_test.py)
      check exit codes and diagnostics without tracebacks for missing CSV
      files, logs, initializer and reducer executables, and invalid `acreate`
      templates (unknown fields, unmatched braces and invalid formats).
      Short and long CSV rows leave `aenv` output empty even after a valid
      input file. The [command tests](test/command_test.py) check exit
      status 1 for an `OSError` without an error number. The [shell tests](test/shell_test.py)
      check that every formatter rejects NULs and non-string values.
- [x] **7. Check SQLite cleanup.** The [analyzer test](test/work_analyzer_test.py)
      simulates a failure in `LogAnalyzer.init()` and checks that the
      in-memory SQLite connection closes and the same exception propagates.

Local strict runs with simulated scheduler variables passed all 104 tests
on Python 3.9.25, 3.11.16 and 3.14.8, including the C shell tests.
The [coverage runner](test/run_coverage.py) used Python 3.11.16 and
coverage.py 7.10.7 for both measurements, including command subprocesses.

| Test suite | Statements covered | Branches covered |
| --- | --- | --- |
| Before items 6 and 7 (`bbd5fff`, 98 tests) | 717 of 726 (98.8%) | 151 of 152 (99.3%) |
| After items 6 and 7 (104 tests) | 726 of 726 (100%) | 152 of 152 (100%) |

### CI coverage thresholds

- [x] **8. Introduce CI thresholds.** The [coverage runner](test/run_coverage.py)
      requires **98% statement coverage** and **95% branch coverage**.
      It checks the exact counts in the JSON report independently and
      reports both shortfalls if both checks fail. CI uploads the reports
      even when a threshold is missed. Installation and shell tests remain
      separate checks.

The [threshold tests](test/coverage_test.py) cover equality at the limits,
individual shortfalls hidden by rounding, simultaneous failures and
missing branch measurements. All 108 tests passed locally on Python
3.9.25, 3.11.16 and 3.14.8 with simulated scheduler variables. The Python
3.11.16 run again covered all 726 statements and 152 branches.

## Decisions for separate proposals

| Topic | Decision and evidence needed |
| --- | --- |
| Repeated task attempts | Review the [atools 2.0 design proposal and phased plan](RELEASE_2.0.md) for explicit attempt IDs, timing reports and the upgrade path. The current `aload` still rejects [duplicate attempts](test/data/test_multiple_execs.log) and rolls back that file. |
| Indexed CSV access | Measure aggregate reads when every task scans from the start. Compare indexing costs with the savings on shared storage. Define how to detect stale indexes and preserve CSV record boundaries. |
| Compact task ranges | After step 3, measure peak memory for large arrays. Consider interval-based operations only if materializing sets remains a bottleneck. Verify intersections, gaps and retry selections against the existing set operations. |
