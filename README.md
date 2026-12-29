# tempest-parser

[![Tests](https://github.com/savex/tempest-parser/actions/workflows/tests.yml/badge.svg)](https://github.com/savex/tempest-parser/actions/workflows/tests.yml)
[![Release](https://github.com/savex/tempest-parser/actions/workflows/release.yml/badge.svg)](https://github.com/savex/tempest-parser/actions/workflows/release.yml)
[![Version tracking](https://github.com/savex/tempest-parser/actions/workflows/version.yml/badge.svg)](https://github.com/savex/tempest-parser/actions/workflows/version.yml)
[![PyPI](https://img.shields.io/pypi/v/TempestParser.svg)](https://pypi.org/project/TempestParser/)
![Python 3.11–3.15](https://img.shields.io/badge/python-3.11%E2%80%933.15-blue.svg)
![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20macOS%20%7C%20Windows-blue.svg)
[![License](https://img.shields.io/badge/license-Apache%202.0-green.svg)](https://github.com/savex/tempest-parser/blob/master/LICENSE)

Imports test results from many runs, matches the tests by class, name and options, and builds HTML and CSV
reports to track their statuses over time.

> **Status: maintained.** All six input formats and every report work and are covered by tests in CI.
> The latest release is [3.5.0](https://github.com/savex/tempest-parser/releases/tag/v3.5.0), on
> [PyPI](https://pypi.org/project/TempestParser/). See [Project status](#project-status).

**New in 3.5.0:** the HTML reports use the CSS grid layout by default (add `--html-layout table` for
the old tables), and the unique errors report became a triage tool: it takes a folder of runs and
marks the last run's failures new, recurring or fixed, matches a known issues file
(`--fail-on-unknown` fails CI only on new problems), groups similar messages, groups by exception
type or service, and writes re-run lists and JSON. Code that imports tempest-parser must use the
interfaces 3.1.0 introduced; see the
[changelog](https://github.com/savex/tempest-parser/blob/master/changelog.md) for the details.

## Foreword

When you run tempest, you probably want to review the results in a human manner.

You run it once again... and again... and a couple more times the next day... and you end up with 20+ files
in the `.testrepository` folder. You start digging into how a specific tempest test ran yesterday and how its
result changed today. `grep`, `less`... Brain goes hot.

Honestly, Subunit's CLI output is good enough for reading the word PASSED at the end... and the summary.

So, there is a need to:
- import tempest test results
- match tests by class, test name and options
- produce a report to work with test statuses and track them over time
- have error messages added to the report

## Example reports

Made by `tparser` from four made-up runs in
[tests/data/trending](https://github.com/savex/tempest-parser/tree/master/tests/data/trending); the commands are in
[examples/README.md](https://github.com/savex/tempest-parser/blob/master/examples/README.md). Open a report in the browser with **view**, or download it
with **source**.

| Report | Command | Files |
|---|---|---|
| Trending (grid, the default) | `tparser -d -r trending.html runs/` | [view](https://htmlpreview.github.io/?https://github.com/savex/tempest-parser/blob/master/examples/trending_report_grid.html) · [source](https://github.com/savex/tempest-parser/blob/master/examples/trending_report_grid.html) |
| Trending, table | `tparser -d -r trending.html --html-layout table runs/` | [view](https://htmlpreview.github.io/?https://github.com/savex/tempest-parser/blob/master/examples/trending_report.html) · [source](https://github.com/savex/tempest-parser/blob/master/examples/trending_report.html) |
| Trending, table, without messages | `tparser -r trending.html --html-layout table runs/` | [view](https://htmlpreview.github.io/?https://github.com/savex/tempest-parser/blob/master/examples/trending_report_brief.html) · [source](https://github.com/savex/tempest-parser/blob/master/examples/trending_report_brief.html) |
| Unique errors (grid) | `tparser -e errors.html run_4.log` | [view](https://htmlpreview.github.io/?https://github.com/savex/tempest-parser/blob/master/examples/errors_report_run_4_grid.html) · [source](https://github.com/savex/tempest-parser/blob/master/examples/errors_report_run_4_grid.html) |
| Unique errors, table | `tparser -e errors.html --html-layout table run_4.log` | [view](https://htmlpreview.github.io/?https://github.com/savex/tempest-parser/blob/master/examples/errors_report_run_4.html) · [source](https://github.com/savex/tempest-parser/blob/master/examples/errors_report_run_4.html) |
| Unique errors of 4 runs: marks, known issues, by service | `tparser -e errors.html --errors-view service --known-issues known_issues.txt runs/` | [view](https://htmlpreview.github.io/?https://github.com/savex/tempest-parser/blob/master/examples/errors_report_trending_grid.html) · [source](https://github.com/savex/tempest-parser/blob/master/examples/errors_report_trending_grid.html) |
| Errors JSON of the same | `tparser --errors-json errors.json --known-issues known_issues.txt runs/` | [source](https://github.com/savex/tempest-parser/blob/master/examples/errors_trending.json) |

**Trending report** (`-r`), here in dark mode: one row per test, one column per run, with each run's
totals, times under the statuses (the slowest in bold) and a filter bar. The header and test names stay
in view while scrolling; the icons at the top right switch between system, light and dark colours.

![Trending report, grid layout, dark](https://raw.githubusercontent.com/savex/tempest-parser/master/examples/screenshots/trending_grid_dark.png)

**Trending report, table layout** (`--html-layout table`), for browsers older than 2024: the same
report as an HTML table, in the same colours (dark when the system is).

![Trending report, table layout](https://raw.githubusercontent.com/savex/tempest-parser/master/examples/screenshots/trending_table.png)

**Unique errors report** (`-e`), here of four runs grouped by service: each run's counts, then the
failures, errors and skips grouped by message. Each group shows whether it matches a known issue and the
runs it appeared in, and opens to its tests (the last run's new failures marked), their traces and a
re-run list.

![Unique errors report, grid layout](https://raw.githubusercontent.com/savex/tempest-parser/master/examples/screenshots/errors_grid.png)

## Installing

The latest published version can be installed with pip:

```bash
pip install tempestparser
```

or from a cloned git repo:

```bash
pip install .
```

## Usage

### CSV

The tool was originally made for an "import, match, export" flow: produce a CSV with tests matched by class
and name against the list of tests that was originally executed.

```bash
tparser -c matched.csv tempest.log
```

A folder can be used too:

```bash
tparser -c matched.csv folder1
```

### Trending report

HTML trending report:

```bash
tparser -f t_xml -r trending.html tempest.xml
```

or

```bash
tparser -f t_xml -r trending.html folder1
```

The report has a filter bar: type words from a class or test name, or show only tests that failed in any
run, failed in the last run, or changed status. Each result shows the test's time (the slowest in bold),
and each class row the class's total time per run. Add messages and tracebacks to the report with `-d`
(tracebacks are folded; click **Trace** to open one):

```bash
tparser -f t_xml -r trending.html -d folder1
```

In a detailed report, hover over **FAIL** or **ERROR** to see the failure message without opening
the full trace. This works in both layouts.

The report is laid out with CSS grid: the header and the test names stay in view while scrolling, and
it follows the system's dark mode or a light / dark switch next to the title. It needs a browser from
2024 or later; for older browsers, or if you prefer tables, use the table layout:

```bash
tparser -r trending.html --html-layout table folder1
```

To keep tables without changing every command, set `TPARSER_HTML_LAYOUT=table` (for a CI job, say) or
`default_html_layout=table` in the config file. The option wins over the variable, and the variable over
the config.

### Unique errors report

To avoid scrolling the trending report back and forth, produce a unique errors report of a run:

```bash
tparser -e errors.html single_run.json
```

It groups FAILs, ERRORs and SKIPs by their main message into lists of unique failures, errors and
skips, the groups with the most tests first, under each run's counts and the share of failures held
by the three largest groups. Messages that differ only in uuids, hex ids, IP addresses, quoted names
and numbers share a group: its title is the message with those parts replaced
(`Server <uuid> not found`), with the first test's real message under it. Each group is collapsible,
has a link of its own (`#fail-1a2b3c4d`, the same for the same message on every run) and lists its
tests with their options, uuid, time and folded trace. The grid layout adds a filter, **Expand all** /
**Collapse all** buttons, a **Group by** switch and the same light / dark switch as the trending
report.

The main message is the trace's exception line (`NotFound: Object not found`) unless the result has a
message of its own other than `Details: ...`. Without either, it is the first of the additional lines,
up to its `:` (a skip without any says `No reason given`). Each test shows the text after `Details: `
and the additional lines, which are the trace lines that:
- aren't blank
- don't start with whitespace (regular expression `\s`)
- don't start with `Trace`

**Several runs.** Given a folder, the report takes every run: each group lists the runs it appeared in,
each failure of the last run is marked **new** (it didn't fail in the run before) or **recurring**, and
a **Fixed** section lists the failures of the run before that passed in the last run:

```bash
tparser -e errors.html runs_folder
```

**Known issues.** A known issues file marks each failure group as **known** (with its link) or
**unknown**. Each line is a regular expression, searched in the group's message, then a tab and a link
(or any text); the config key `known_issues` sets a default file:

```text
# lines starting with # are comments
NotFound: Object not found	https://bugs.example.com/1
TimeoutException	sample-bug-2
```

`--fail-on-unknown` exits with code 3 when a failure (`FAIL` or `ERROR`) of the last run matches no known
issue, so a CI step fails only on new problems; it needs no HTML report:

```bash
tparser -e errors.html --known-issues known.txt --fail-on-unknown runs_folder
```

**Views, re-run lists and JSON.** `--errors-view exception` (or `service`) puts the groups under a
heading per exception type (or per service: compute, network, ...); the grid layout switches between
the views in the page. Each group of the grid layout can copy or download a re-run list, one regular
expression per test that finds it whatever its tags, for `stestr run --include-list` or
`tempest run --include-list`. `--errors-json` writes the runs, the groups, their marks and tests as
JSON for bug trackers and dashboards:

```bash
tparser -e errors.html --errors-json errors.json --errors-view service runs_folder
```

### Other inputs and CI

To parse k8s conformance reports, use the raw XML format:

```bash
tparser -f r_xml -r conformance.html conformance.xml
```

Conformance and other k8s tests are often spread across several files. They can be combined into a single
report:

```bash
tparser -d -r tests.html -f r_xml --force-single conformance_folder
```

You can also leave specific statuses out of the report, say 2k+ SKIPs. `--omit-status` can be used several
times:

```bash
tparser -d -r tests.html -f r_xml --force-single --omit-status OK conformance_folder
```

Results can be piped in as a subunit stream:

```bash
stestr last --subunit | tparser -r trending.html
```

In a CI pipeline, write a JSON summary of the runs and fail the step (exit code 3) when tests failed:

```bash
stestr last --subunit | tparser -r trending.html -j summary.json --fail-on FAIL --fail-on ERROR
```

### Options

| Option | Meaning |
|---|---|
| `-f, --input-format` | `log`, `t_xml`, `r_xml`, `json`, `csv` or `subunit`. Detected from the extension when omitted; stdin defaults to `subunit`. |
| `-r, --html-trending-filename` | Write the HTML trending report. |
| `--xml-time-unit` | Unit of XML test times, `s` or `ms`. Without it, a file with whole numbers only is read as milliseconds. |
| `--html-layout` | HTML report layout (`-r` and `-e`): `grid` (CSS grid, sticky headers, light / dark switch; the default) or `table` (for old browsers). Default: `TPARSER_HTML_LAYOUT`, else the config's `default_html_layout`, else `grid`. |
| `-e, --html-errors-filename` | Write the HTML unique errors report. With a folder of runs, the last run's failures are marked new or recurring and the fixed ones get a section. |
| `--errors-view` | How the errors report first shows its groups: `message` (the default), `exception` or `service`. |
| `--errors-json` | Write the errors report's groups (key, example, kind, marks, tests) as JSON. |
| `--known-issues` | Known issues file for the errors report (lines of `pattern<TAB>link`). Default: the config's `known_issues`. |
| `--fail-on-unknown` | Exit with code 3 when a failure of the last run matches no known issue. |
| `-c, --csv-file` | Write the CSV report. |
| `-j, --json-file` | Write a JSON summary: per run its name, file, date, counts per status, tests missing from the run (`na`) and not in the baseline (`added`), and total time. |
| `--fail-on` | Exit with code 3 when any run has a test with this status (`FAIL`, `ERROR`, ...). Repeatable. |
| `-d, --detailed` | Include messages and tracebacks. |
| `-i, --include-required` | Add the baseline test list from the config as the first column. |
| `--omit-status` | Leave tests with this status (`OK`, `FAIL`, `ERROR`, `SKIP`, ...) out. Repeatable. |
| `-q, --quiet` | Print errors only. |
| `-V, --version` | Print the version and exit. |
| `--force-single` | Treat all files in a folder as a single run. |
| `--run-name` | Name of the run in the reports instead of the file name (single file or stdin). |
| `--run-date` | Date of the run, ISO 8601 (`2026-11-23T14:30`, UTC unless an offset is given), instead of the file's modification time (single file or stdin). |
| `--config-file` | Use this config file (absolute path) instead of the packaged one. |

## Imported formats

### .log files
Tempest console output, captured with a redirect (`tempest run ... | tee tempest.log`), from a CI job
log, or from the numbered files in the `.testrepository` folder. Both the current stestr layout
(`{0} tempest.api....test_x [1.2s] ... ok`, with `Captured traceback:` sections, the `Totals` summary
and `stestr --slowest`) and the older testr layout (class lines with indented test lines) are read.
CI timestamp prefixes such as `2026-01-01 10:00:00.123456 | ` are removed. The log has no date: give one
with `--run-date`, or the file's modification time is used.

### .xml files
jUnit XML files exported from subunit (`t_xml`, the default for `.xml`), or raw jUnit XML from k8s
conformance and pytest (`r_xml`, test names used as is).

### .json files
[Rally](https://github.com/openstack/rally) tool export:

```bash
rally verify results --json --output-file result1.json
```

### .csv files
CSV files exported by tparser itself (`-c`), or xunit CSV files. An export with several runs imports
back as the same runs, dated from its header and named after their files when it was written with `-d`;
a baseline column (`-i`) comes back as the `required` run. So a CSV can stand in for the original files:

```bash
tparser -c all_runs.csv folder1
tparser -r trending.html all_runs.csv
```

### .subunit files
Subunit v2 streams saved to a file.

## Project status

| Part | State |
|---|---|
| Input: Tempest log, subunit, jUnit XML (Tempest and raw / k8s), Rally JSON, CSV | Done |
| Reports: HTML trending (grid and table layouts), HTML unique errors, CSV, JSON summary, errors JSON | Done |
| Errors report triage: several runs, known issues, similar messages grouped, views, re-run lists | Done in 3.5.0 |
| Tests (smoke, functional, integration) and CI on Linux and Windows, Python 3.11–3.15 | Done; macOS only by hand for now |
| Tag-based versioning, Bump version and Release workflows | Done; 0.3.0, 3.0.0, 3.1.0 and 3.5.0 were released through them |
| Upload to PyPI from CI | Done (on from 3.0.0) |
| Project rules for contributors ([CLAUDE.md](https://github.com/savex/tempest-parser/blob/master/CLAUDE.md)) | Done |

The plan is in [documents/plan.md](https://github.com/savex/tempest-parser/blob/master/documents/plan.md) and
[documents/refactoring.md](https://github.com/savex/tempest-parser/blob/master/documents/refactoring.md), the specification in
[documents/specs.md](https://github.com/savex/tempest-parser/blob/master/documents/specs.md) and the changes in [changelog.md](https://github.com/savex/tempest-parser/blob/master/changelog.md).

## Development

With [uv](https://docs.astral.sh/uv/), which creates `.venv` from `uv.lock`:

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run ruff check .
```

```bash
uv run mypy
```

```bash
uv run python scripts/check-test-tags.py
```

Without uv (pip 25.1 or newer): `python3 -m venv .venv`, then
`.venv/bin/pip install -e . --group dev`.

Dependencies are declared in `pyproject.toml`; after changing them, run `uv lock` and commit `uv.lock`.
Dependabot proposes weekly updates for `uv.lock` and the GitHub Actions.

Tests live in `tests/smoke`, `tests/functional` and `tests/integration`; the folder is the test's tag
(`pytest -m smoke` runs one tag). Sample inputs are in `tests/data`.

Versions come from `v*` git tags: setuptools-scm reads the tag when the package is built, and commits
after a tag build as `X.Y.Z.devN`. `scripts/version.sh versions` shows the latest tag and the newest
`changelog.md` release, and whether they agree; see the script's header for the other commands.

CI (`.github/workflows`):
- **Tests** runs on pull requests and pushes to `master`: ruff, mypy, actionlint, package build and
  `twine check`, version and test-tag checks, then the tests on ubuntu and Windows with Python
  3.11–3.15, with a minimum coverage (`fail_under` in `pyproject.toml`). macOS is inactive for now:
  run the workflow by hand with `os=macos`.
- **Version tracking** reports the version on every push to `master`.
- **Bump version** (manual) picks the next version, updates `changelog.md`, commits
  `Release vX.Y.Z`, tags it and starts **Release**.
- **Release** builds the sdist and wheel, smoke-tests them and publishes a GitHub release with the
  changelog section as notes. It then uploads to TestPyPI through the GitHub environment `stage` and,
  after that, to PyPI through `prod` (trusted publishing). Each upload runs only when its environment's
  variable `PUBLISH` is `true`, and both environments accept only `v*` tags and `master`.

## Credits

Thanks to Dmitry Bogun, Alexey Diyan and Dmitriy Zapeka.
