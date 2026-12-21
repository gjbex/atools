# Contributing to atools

Bug reports, examples, documentation fixes and code changes are welcome.
The [design goals](docs/design_goals.md) explain what users should be able
to rely on when combining tools or resuming an array.

The [coding standards and development guidelines](AGENTS.md) apply to
both human contributors and AI coding agents.

## Report a problem or propose a feature

Search the [GitHub issues](https://github.com/gjbex/atools/issues) for
related work. For a bug, include the smallest script, input and command
that reproduce it, the expected result and the actual output. Mention
the `atools` version or commit, Python version, shell and scheduler where
relevant. Replace private data and cluster identifiers with sample values.

For a feature, describe the job script you use today and how it would
change. If the proposal changes existing command output, log formats or
retry behaviour, discuss the impact in an issue before investing in a
large implementation.

## Run the unit tests

From the repository root, run the following in a Unix shell with Python 3.9
or later. Test runtime changes on Python 3.9 to catch accidental use of
newer syntax or standard library APIs.
No installation or scheduler access is needed.

```bash
(
    cd test || exit 1
    PYTHONPATH=../lib python3 -m unittest discover -p '*_test.py'
)
```

The tests read fixtures relative to `test/`. Add regression tests in a
file matching `*_test.py` and small sample inputs in `test/data/`. For a
bug fix, check that the test fails before the fix and passes afterwards.

## Automated checks

[GitHub Actions](.github/workflows/ci.yml) runs the source tests on Python
3.9 through 3.15 on pushes and pull requests. It sets `ATOOLS_STRICT_TESTS=1`
so known defects fail the run. The matrix, coverage and installation jobs
install both `csh` and `tcsh`. Local tests skip checks for missing shells.
The installation job uses Python 3.9. The strict documentation build uses
the Python 3.11 environment described below.

The quality job installs ShellCheck from the Ubuntu repositories. Run
the same check from the repository root in Bash with ShellCheck available.
The `-x` option lets it follow the shared wrapper code in `lib/atools.sh`.
The generated interpreter configuration is exercised by the installation
tests. Neither ShellCheck nor the Python development tools are needed to
run the installed commands.

```bash
shellcheck -x lib/atools.sh bin/a* test/run_tests.sh \
    reduce/empty_* reduce/reduce_{body,csv,text}
```

To reproduce the development checks, run these commands from the repository
root in a separate Python 3.11 virtual environment.

```bash
python -m pip install -r requirements-ci.txt
ruff check --isolated --target-version py39 --select E4,E7,E9,F,I lib/vsc lib/*.py
mypy --python-version 3.9 lib/vsc lib/*.py
ATOOLS_STRICT_TESTS=1 python test/run_coverage.py
```

The [coverage runner](test/run_coverage.py) combines data from the test
process and commands launched from temporary copies of the source tree.
It maps both the Python commands in `lib/` and the body reducer in
`reduce/` back to the checkout before generating reports.
It ignores `ATOOLS_TEST_PREFIX`. The command that checks whether `arange`
works without SQLite runs without instrumentation because coverage.py
imports SQLite. Ordinary unit tests do not require coverage.py.

Open `htmlcov/index.html` locally or download and extract the
`coverage-report` artifact from the GitHub Actions run. The HTML report
and the terminal table combine statements and branches. The runner also
prints each percentage separately and saves the counts in
`htmlcov/coverage.json`. The runner requires at least **98% statement
coverage** and **95% branch coverage**. It checks each metric independently
using the exact counts in the JSON report. If either falls short, the
runner exits with an error and CI uploads the reports for inspection.

After the coverage job succeeds on a push to `development`, a separate
job publishes the rounded statement percentage to `coverage.json` on the
`coverage-badge` branch. It uses the built-in GitHub token and needs
permission to create and update that branch. Shields.io reads this file
for the README badge. Cached percentages may take a few minutes to refresh.

## Check an installation

Use this extra check for changes to command wrappers, configuration or
packaging. Start in a clean checkout with Bash, GNU Make, M4 and Python
3.9 or later. To test a specific interpreter, set `PYTHON` to its absolute
path when running `./configure`.

`./configure` records the interpreter path in `conf/atools_python.sh` and
rewrites the tracked file `conf/atools.conf`. Save any local configuration
first. A temporary install prefix keeps the installed tools separate from
your usual installation.

```bash
work=$(mktemp -d) &&
prefix="$work/atools install" &&
ln -s "$(command -v python3)" "$work/test python" &&
PYTHON="$work/test python" ./configure --prefix="$prefix" &&
./test/run_tests.sh &&
make install &&
ATOOLS_TEST_PREFIX="$prefix" ./test/run_tests.sh &&
"$prefix/bin/arange" -t 1-3
```

The last command should print `1-3`. With `ATOOLS_TEST_PREFIX` set, the
subprocess tests run the installed wrappers. Use a disposable installation
with the default Slurm, Bash and text reduction settings. The tests simulate
the scheduler. Without that variable the tests use a temporary copy of the
source tree. Direct Python tests always exercise the checkout.

If you change `configure.ac` or a
`Makefile.am`, run `./autogen.sh` with Autoconf and Automake installed
before configuring. Review generated changes with `git diff` and leave
unrelated local settings out of your commit.

## Check the source distribution

Set the release version only in `AC_INIT` in [configure.ac](configure.ac).
Run `./autogen.sh` after changing it and commit the regenerated build
files. Running `./configure` substitutes `@PACKAGE_VERSION@` in
[`_version.py.in`](lib/vsc/atools/_version.py.in). The generated
`_version.py` is installed with the package and ignored by Git.
All six commands use `vsc.atools.__version__`. An unconfigured checkout
reads the version from `configure.ac` so source tests still work.

The Python 3.9 installation job builds and tests the distribution archive.
In a clean disposable checkout with Python 3.9 on `PATH`, run

```bash
PYTHON="$(command -v python3)" ./configure &&
make dist &&
python3 test/check_distribution.py atools-*.tar.gz
```

Pass exactly one locally built archive. The [distribution checks](test/check_distribution.py)
unpack fresh copies in temporary directories, verify that the template
and license are included and reject generated site settings. They also
check that configuration fails without the template. Each supported
scheduler gets its own installation and a simulated job. The checkout's
full suite runs against the installed Slurm wrappers. This requires the
same tools as the installation check above, plus GNU Make, tar and M4.
Live scheduler accounting requires a separate cluster run.

## Check documentation changes

Edit the Markdown pages in [docs](docs/) and add new pages to the
navigation in [mkdocs.yml](mkdocs.yml). To build the site locally with
the Python version used by Read the Docs, run these commands from the
repository root.

```bash
python3.11 -m venv .venv-docs
.venv-docs/bin/python -m pip install -r requirements.txt
.venv-docs/bin/python -m mkdocs build --strict
```

Open `html_docs/atools/index.html` to check the result. Keep the virtual
environment and generated site out of your commit.

## Submit a pull request

Work on a topic branch in your fork. Keep the change focused and link
any related issue. In the pull request, explain what changed for users
and list the checks you ran.

* Update the relevant command documentation and examples when behaviour
  changes.
* For scheduler-specific changes, identify the systems you tested and
  distinguish simulated environments from actual cluster runs.
* For changes to logging or recovery, show which tasks would run again
  after a partial failure, both with and without `--redo`.
