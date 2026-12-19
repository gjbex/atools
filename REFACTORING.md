# Refactoring atools for Python 3.9

The aim is to make the six commands easier to test and maintain while
keeping existing job scripts working. Start with **1. Protect the command
interfaces**. Each numbered section describes a proposed pull request.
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

- [ ] Add subprocess tests for `acreate`, `aenv`, `alog`, `arange`, `aload`
      and `areduce`. Use temporary files and simulated scheduler variables.
      Check exit status, standard output, standard error and generated files.
- [ ] Exercise an end-to-end job with successful, failed and interrupted
      tasks. Verify the exact IDs returned with and without `--redo` when
      supplying logs from multiple submissions.
- [ ] Cover explicit task ranges without CSV input, single-column CSV files,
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

- [ ] [areduce](lib/areduce.py) runs past the end of the ID list when all
      inputs are missing. Handle that case explicitly. With `--rm_orig`,
      remove only files successfully reduced. Test missing inputs and a
      failing reducer using disposable files.
- [ ] [aenv](lib/aenv.py) treats `--id 0` as an omitted option. Distinguish
      an absent ID from an invalid one and validate one-based CSV row
      numbers even when a scheduler ID is available.
- [ ] Report a missing configuration file by name without a traceback.
- [ ] [Shell assignments](lib/vsc/shell.py) can change literal CSV values.
      Validate variable names and test round trips for spaces, quotes,
      dollar signs and backslashes in each supported shell. Preserve the
      intentional `PATH` expansion in [acreate](lib/acreate.py).
- [ ] [aload](lib/aload.py) tries to format missing statistics as numbers
      when no task has finished. Cover empty logs, unfinished jobs and
      `--no_failed` excluding all results.
- [ ] [LogAnalyzer.reset()](lib/vsc/atools/work_analysis.py) uses SQL
      parameters for table names. Use fixed statements for the known
      tables and verify that the database can be reused after a reset.

**Done when** each regression test fails on the original code and passes
with its fix. Verify diagnostics and exit codes as well as successful
results. Keep repeated task attempts for the separate design decision below.

## 3. Make task range formatting scale

- [ ] Replace repeated `pop(0)` calls in
      [set2int_ranges()](lib/vsc/atools/int_ranges.py) with one forward
      pass over the sorted IDs. Extract formatting of a single interval.
- [ ] Compare exact output for empty, singleton, contiguous and sparse
      sets. Check that parsing the formatted result recovers each nonempty
      input set. The review prototype matched all 4,096 subsets of IDs
      0 through 11.
- [ ] Time formatting alone before and after the change on the same host.
      Build the input sets outside the timed region. Record the Python
      version, input sizes and repetitions.

**Done when** output is unchanged and doubling the size of a large
contiguous set no longer roughly quadruples the formatting time. The
following local WSL measurements used Python 3.9.25 and the fastest of
three runs. They provide a comparison for the prototype, not a CI limit.

| Input set | Original | Iterator prototype |
| --- | ---: | ---: |
| `set(range(1, 80001))` | 316 ms | 3.0 ms |
| `set(range(1, 160001, 2))` | 346 ms | 13.5 ms |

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
| Repeated task attempts | [The retry fixture](test/data/test_multiple_execs.log) triggers a duplicate primary key in `aload`. Decide whether statistics count all, successful or latest attempts. Consider retaining all attempts with filters. Specify how to pair events across submissions and handle existing `--db` files before changing the schema. |
| Indexed CSV access | Measure aggregate reads when every task scans from the start. Compare indexing costs with the savings on shared storage. Define how to detect stale indexes and preserve CSV record boundaries. |
| Compact task ranges | After step 3, measure peak memory for large arrays. Consider interval-based operations only if materializing sets remains a bottleneck. Verify intersections, gaps and retry selections against the existing set operations. |
