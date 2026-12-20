# Refactoring atools for Python 3.9

The aim is to make the six commands easier to test and maintain while
keeping existing job scripts working. The next step is **4. Modernize the
shared library**. Each numbered section describes a pull request.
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

- [ ] In [lib/vsc/atools](lib/vsc/atools/), introduce annotations on public
      functions and simplify older idioms with f-strings, `super()`,
      `enumerate()`, context managers and `pathlib` where helpful.
      Keep mechanical edits separate from behaviour changes.
- [ ] Consolidate application errors under `ArrayToolsError`. Preserve
      error numbers, chain underlying exceptions and let each command
      translate errors into diagnostics and exit codes.
- [ ] Evaluate a frozen dataclass for [LogEvent](lib/vsc/atools/log_parser.py).
      Separate timestamp parsing from event representation. Test existing
      constructor calls and exact log serialization before changing either.
- [ ] Give the result of `compute_items_todo()` named fields using
      `NamedTuple`. Preserve the unpacking order `todo, completed, failed`.
- [ ] Separate SQLite statistics from task selection. Keep the explicit
      timestamp serialization and close connections reliably. Offer a
      streaming event iterator for order-independent task selection while
      preserving chronological order for existing sorted parser calls.

**Done when** existing callers still work, log entries round-trip exactly,
and task selections and durations agree for out-of-order events, equal
timestamps and multiple logs. Verify that `arange` can run without loading
the SQLite analysis code.

## 5. Simplify the command implementations

- [ ] Load [configuration](lib/vsc/atools/config.py) once per invocation.
      Centralize default paths, validation and overrides. Keep scheduler
      environment variable names in the configuration.
- [ ] Share CSV dialect detection and row iteration between
      [aenv](lib/aenv.py) and [work analysis](lib/vsc/atools/work_analysis.py).
      Preserve `--sniff`, `--no_sniffer`, row numbering and the shortest
      input file rule. Stop reading once the requested row is found.
- [ ] Introduce `create_parser()`, `run(options)` and `main(argv=None)`
      one command at a time. Return exit codes from `main()` and raise
      `SystemExit` at the entry point. Share only common CLI behaviour.
- [ ] Keep installed command tests alongside direct tests of parsing and
      execution. Update help, examples and documentation where necessary.

**Done when** all six installed commands pass the interface checks from
step 1, including explicit configuration overrides and independent use of
`aenv` and `arange`.

## Automated checks

This work can start after step 1. Keep development tools separate from
runtime dependencies.

- [ ] Run `unittest` in GitHub Actions on Python 3.9 through 3.15. Include
      an installation check at the minimum version and a strict MkDocs build
      in the documentation environment.
- [ ] Evaluate Ruff with a Python 3.9 target, mypy for annotated modules
      and coverage.py to locate untested paths. Introduce checks gradually
      so unrelated formatting changes stay out of functional patches.

## Decisions for separate proposals

| Topic | Decision and evidence needed |
| --- | --- |
| Repeated task attempts | `aload` now rejects [duplicate attempts](test/data/test_multiple_execs.log) with a diagnostic and rolls back that file. Decide whether statistics should count all, successful or latest attempts. Specify how to pair events across submissions and handle existing `--db` files before changing the schema. |
| Indexed CSV access | Measure aggregate reads when every task scans from the start. Compare indexing costs with the savings on shared storage. Define how to detect stale indexes and preserve CSV record boundaries. |
| Compact task ranges | After step 3, measure peak memory for large arrays. Consider interval-based operations only if materializing sets remains a bottleneck. Verify intersections, gaps and retry selections against the existing set operations. |
