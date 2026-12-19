# Working on atools

Read the [design goals](docs/design_goals.md) before changing or reviewing
behaviour. Use the [contributing guide](CONTRIBUTING.md) for test commands,
installation checks and documentation builds.

## Python

* Follow PEP 8. Use four spaces per indentation level and aim for 79
  characters per line. Keep formatting changes local to the code you edit.
* Use descriptive `snake_case` names for functions and variables,
  `CapWords` for classes and `UPPER_CASE` for module constants. Separate
  standard library imports from project imports with a blank line.
* Keep functions focused. Document public interfaces and explain assumptions
  such as how task IDs map to input rows. Use context managers for files.
* Prefer modern Python idioms compatible with the minimum version documented
  in the [README](README.md#requirements). Flag any change that would raise
  that minimum. Keep runtime code within the standard library unless a new
  dependency and its deployment on compute nodes have been justified.
* Keep argument parsing and output formatting in the command modules under
  `lib/`. Put shared logic in `lib/vsc/atools/`. Raise specific exceptions
  there and translate them into diagnostics and exit codes at the command
  boundary. Follow the existing `ArrayToolsError` conventions for new
  application errors.

## Shell and scheduler interfaces

* Keep the Bash wrappers in `bin/` small. Quote path expansions, forward
  arguments with `"$@"` and preserve the command's exit status.
* Treat standard output as an interface to job scripts. Send diagnostics
  to standard error. When emitting shell assignments, quote values for the
  target shell and test spaces, quotes and shell metacharacters.
* Define scheduler variable names in `conf/atools.conf.m4`. Check the
  generated configuration and avoid committing local settings from
  `./configure`.
* When adding work to a task, consider the cost across the entire array.
  Look for repeated input scans, process launches and shared file system
  operations.

## Verification

* Add focused `unittest` cases in `test/*_test.py` for changed behaviour.
  Keep tests independent of a live scheduler. For recovery changes, use
  the [three-task example](docs/design_goals.md#preserve-task-identity-across-submissions)
  to check which IDs remain with and without `--redo`.
* Update command help, documentation and examples when their behaviour
  changes. Run the relevant checks in the contributing guide and report
  what you verified. Distinguish simulated scheduler environments from
  actual cluster runs.
