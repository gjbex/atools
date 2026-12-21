# Change log

## Release 1.6.0

All six commands now support [`--version`](install.md#usage). Use it to
compare the release on a login node with the one in a batch job.

### Upgrading from 1.5.2

* **Check Python on login and compute nodes.** All six commands require
  Python 3.9 or later and use the standard library. The [installer](install.md)
  records the interpreter path and generates local settings from the
  configuration template included in the archive.
* **Regenerate Bash jobs.** The [template](acreate.md#job-failures)
  stops on setup errors and returns application failures to the scheduler.
  Review [dependent jobs](arange.md#dependencies-after-a-failure).
  Existing generated scripts keep their old logic.
* **Check CSV headers and IDs.** [aenv](aenv.md) requires valid shell
  names and positive, one-based row IDs. Malformed rows produce no
  partial assignments. Quotes, backslashes and dollar signs remain
  literal. Perform intentional variable expansion in the job script.
* **Allow space for a new result.** Built-in [reductions](areduce.md#repeating-a-reduction-safely)
  replace results after success. Text and body modes no longer append to
  old results. Overlapping inputs and outputs are rejected. With
  `--rm_orig`, deletion starts only after the whole reduction succeeds.
  Custom scripts still write directly to the requested output.
* **Update CSV readers.** The second column of
  `aload --list_slaves --csv` is now `task ID` instead of `count`.
  The column order and values are unchanged.

### Recovery and timing

* [arange](arange.md) processes log events without sorting the entire
  history, formats ranges in one pass after sorting IDs and runs without
  SQLite. A success in any supplied log excludes the task even with
  `--redo`. Keep the original data rows in the same order.
* [aload](aload.md) reports empty timing selections clearly. It still
  accepts only one start and one end per task ID in a database. A
  duplicate rolls back that file and returns status 33. Analyse attempts
  in separate databases. Use all relevant logs together for recovery.

The 1.x log format and SQLite schema are unchanged. The source archive
includes the matching user guides and examples for offline reference.

## Release 1.4.2
* Workaround for data files that have only a single column.
* Fixes in documentation and example.
* Fix in autotools file that impacted installation

## Release 1.4.1
* Bug fixes for installation of body reduce mode.
* Bug fix in `areduce` for actually using body mode
* According to principle of least surprise, changed installation default
    mode from csv to text.
* Regenerated `configure`.

## Release 1.4
* Added `acreate` command to automatically add `atools` features to a job
    script.
* `areduce` can now pass arguments to `empty` and `reduce` script for
    to make implementations of non-trivial cases more generic.
* Added `body` reduction mode to `arecude`.
* Improved installation procedure so that fiddling with the configuration
    file after installation is no longer required.

## Release 1.3
* Added unit testing for all modules.
* Improved installation procedure, now uses autotools.
* Added documentation.
* Bug fixes to aload.
* Implemented `--rm_orig` in `areduce`.

## Release 1.2
* Added `aload` to easily analyze load balance and task run time
    distributions.

## Release 1.1
* Added `areduce` to easily aggregate individual task output into a single
    file.
* Minor bug fixes.

## Release 1.0
* Initial release.
