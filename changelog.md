# Changelog

All notable changes to tempest-parser, newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

Versions come from `v*` git tags; `scripts/version.sh` keeps `setup.py` and this file in line with them.

Every commit that changes behaviour, configuration, interfaces, tooling or documents adds a line under
**Unreleased**. On release, **Bump version** turns that section into the new version.

Sections: **Added**, **Changed**, **Deprecated**, **Removed**, **Fixed**, **Security**.

## [Unreleased]

### Added
- Hover over a FAIL or ERROR cell in either detailed trending report to see its failure message
  ([#1](https://github.com/savex/tempest-parser/issues/1)).

## [3.5.1] - 2026-12-01

### Changed
- README: what is new in 3.5.0, the errors report in a section of its own (several runs, known issues,
  views, re-run lists, JSON), the 3.5.0 status; examples: the 4-run errors report grouped by service,
  its JSON (`examples/errors_trending.json`) and a screenshot of it.

## [3.5.0] - 2026-12-01

**Upgrading to 3.5.0.** The removals 3.1.0 announced for 4.0.0 come in 3.5.0, together with the grid
layout as the default and the errors report work (plan items 36–47). HTML reports are now made in the
grid layout unless you ask for tables: add `--html-layout table`, set `TPARSER_HTML_LAYOUT=table`, or
put `default_html_layout=table` in your config file to keep the old look. Code that imports
tempest-parser must use the interfaces 3.1.0 introduced (run it once under 3.1.0 with
`-W error::DeprecationWarning` to find the old calls). Config booleans other than `true`/`false`,
`yes`/`no`, `on`/`off`, `1`/`0` are now errors.

### Added
- `TPARSER_HTML_LAYOUT` environment variable and `default_html_layout` config key (`grid` or `table`):
  the HTML layout when `--html-layout` isn't given. Precedence: option, variable, config, `grid`; an
  unknown value is an error naming where it came from (plan item 32).
- Grid reports end with a line pointing old browsers to `--html-layout table`.
- Errors report: an **Errors** section for `ERROR` results, between fails and skips (plan item 36).
- Errors report: each run's counts and the share of failures in the three largest groups at the top;
  `--errors-view exception|service` puts the groups under their exception type or service (a
  **Group by** switch in the grid layout); each grid group can copy or download a re-run list for
  `stestr run --include-list`; `--errors-json FILE` writes the groups as JSON (plan items 42, 46
  and 47).
- Errors report of several runs: `-e` takes a folder. Each group lists its runs; the last run's
  failures are marked **new** or **recurring** against the run before, and a **Fixed** section lists
  the failures of the run before that passed in the last run (plan item 44).
- `--known-issues FILE` and the config key `known_issues`: lines of `pattern<TAB>link` mark the errors
  report's failure groups **known** (with the link) or **unknown**; `--fail-on-unknown` exits with code
  3 when a failure of the last run matches no known issue (plan item 45).
- Errors report: each test's whole trace, folded; each group has a link of its own
  (`#fail-1a2b3c4d`), which stays the same for the same message, and opening it opens the group
  (plan item 43).
- `documents/refactoring.md`: items 36–47 (section M) plan improvements to the unique errors report;
  they ship with the grid default and the removals as 3.5.0 (instead of 4.0.0 and 4.x).

### Changed
- `--html-layout` defaults to `grid`, the layout with sticky headers, a light / dark switch and
  collapsible error groups: it handles large runs better and is what new users should see first. `table`
  stays for browsers older than 2024 (plan item 32). The examples and the README show grid first.
- The table layout uses the grid layout's colours (one table of light and dark values in
  `templates/_colors.html`, dark when the system is) and its legend; the table errors report groups
  messages in `<details>` elements instead of its own toggle script.
- Errors report: both layouts show each test's class, name, options, uuid and time and have one title,
  "Errors report"; trace lines are shown one per line; the groups with the most tests come first
  (plan items 37–39).
- Config: a boolean outside `configparser`'s words (`yeah`, `yup`, `certainly`, `uh-huh`, `t`, `y`, ...) is
  an error (exit code 1) instead of a warning.
- Errors report: messages that differ only in uuids, hex ids, IP addresses, quoted names and
  numbers share a group, titled with those parts replaced (`Server <uuid> not found`) and the first
  test's message as its example (plan item 40).
- Errors report: when the trace ends with an exception line (`NotFound: Object not found`), that line
  is the main message instead of a `Details: ...` message or the text up to the first `:`; the
  details stay the second line (plan item 41).
- CI: the macOS test jobs are inactive for now (they often waited for a runner until they were
  cancelled); pushes and pull requests test ubuntu and Windows, and the Tests workflow still runs
  macOS by hand with `os=macos`.

### Removed
- `TestsManager.split_test_name` and `tempest_log_parser.split_test_id`: use
  `tempest_parser.manager.names.parse_test_id`.
- `TestsManager.add_result_for_test` and `add_fail_data_for_test`: use `add_result` and `add_fail_data`.
- The keyword arguments of the importers, `make_importer` and `do_parse_file` (`status_filters`,
  `run_name`, `run_date`, `force_single_execution`, `use_raw_names`, `time_unit`, `force_single`,
  `filters`, `xml_time_unit`): pass `options=ImportOptions(...)`.
- `tempest_parser.utils` (`ParserConfigFile`): use `tempest_parser.config.load_config`.

### Fixed
- Errors report: `ERROR` results (setUpClass failures and the like) were left out.
- Errors report: a jUnit XML trace starting with `failure:` gave the main message `failure`.
- Errors report: a skip without a reason was grouped under "Fail message can't be extracted"; it is
  "No reason given" now. A blank line in a trace no longer makes main messages such as ", ValueError".

## [3.1.0] - 2026-12-01

### Added
- `tempest_parser.manager.names`: `parse_test_id(text, raw=False, any_package=False)` returns a `TestId`
  (class, name, uuid, options, tags, setup); one parser for the test ids of every format (plan item 28).
- `Status.parse(word)`: the status for a result word of any format; every importer uses it instead of
  its own table (plan item 27).
- `TestsManager.add_result(run, test_id, result, short=False, bare=False)` and
  `add_fail_data(run, test_id, message, trace, short=False)`: take a `TestId` and a `Result`; a
  `TestId` with `setup` set is a class fixture failure (plan item 29).
- JSON summary: `na` (tests of other runs or the baseline list missing from the run) and `added` (tests
  of the run not in the baseline list) for each run, the counts the HTML trending reports show
  (plan item 31).
- `tempest_parser.reports.errors`: `group_by_message(tm, runs)` groups the failures and skips of the
  errors reports by main message into `ErrorEntry` items (plan item 30).
- `ImportOptions` (`tempest_parser.manager.options`): status filters, run name and date, force-single
  name, raw names and XML time unit in one frozen dataclass; every importer, `make_importer` and
  `do_parse_file` take it as `options`. `tparser.IMPORTERS` maps each input format to its importer;
  `RawXMLImporter` imports `r_xml` (plan item 33).
- `tempest_parser.config`: `load_config(path=None) -> Config` (`test_list`, `detailed`), and
  `tempest_parser.resources` for the paths of package files (plan items 34 and 35).
- `documents/refactoring.md`: the refactoring plan (items 26–35), including making the grid layout the
  default in 4.0.0 with `--html-layout table` and a config key as the fallback.

### Changed
- Test ids split the same way in every format: a subunit, XML or Rally id `test_x(ipv6)` without tags
  now splits off `(ipv6)` as options, as the `log` parser already did, so the tests match across
  formats. Whole log lines are no longer taken for test ids.
- jUnit XML import: `XMLImporter.parse` is a short loop over test cases; the message and trace of a
  failure (several tracebacks, k8s, pytest, plain) come from `XMLImporter._failure` (plan item 26).
  Results are the same as before.
- Log import: the failure details of a test without a uuid now find the test whatever its uuid, as
  its result already did.
- HTML reports: the run totals come from `TestsManager.summarize`, which now counts `na` and `added`
  and matches statuses without regard to case; `_HTMLReport._count_totals` is gone. The errors
  templates read `fails` and `skips` (was `uniqie_fails` and `unique_skips`). Reports are the same.
- Package files (templates, baseline lists, the config file) are found through `importlib.resources`;
  no module computes the package folder any more. Templates load with Jinja2's `PackageLoader`.
- Config: booleans are read with `configparser` (`on`/`off` now work); keys a custom file leaves out
  keep their defaults instead of stopping the run.
- Status words are read without regard to case in every format (`SUCCESS` in Rally JSON is `OK`).
- Release: uploads go through two GitHub environments with trusted publishing, `stage` (TestPyPI) and
  then `prod` (PyPI, the publisher PyPI now has); each upload runs only when its environment's
  variable `PUBLISH` is `true`, and both accept only `v*` tags and `master`. The repository variable
  `PYPI_PUBLISH` and the environment `pypi` are no longer used.

### Deprecated
- `TestsManager.split_test_name` and `tempest_log_parser.split_test_id`: use
  `tempest_parser.manager.names.parse_test_id`. They still work and emit a `DeprecationWarning`; they
  go in 4.0.0.
- `TestsManager.add_result_for_test` and `add_fail_data_for_test`: use `add_result` and
  `add_fail_data`. They still work and emit a `DeprecationWarning`; they go in 4.0.0. Their
  `class_name_short` switch now finds the class, which it never did as the options weren't passed on.
- The keyword arguments of the importers (`status_filters`, `run_name`, `run_date`,
  `force_single_execution`, `use_raw_names`, `time_unit`), `make_importer` and `do_parse_file`
  (`force_single`, `filters`, `run_name`, `run_date`, `xml_time_unit`): pass `options=ImportOptions(...)`.
- `tempest_parser.utils.config.ParserConfigFile`: use `tempest_parser.config.load_config`.
- Config booleans outside `configparser`'s words (`yeah`, `yup`, `certainly`, `uh-huh`, `t`, `y`, ...):
  still read as before, with a logged warning.

### Fixed
- Rally JSON and xunit CSV: an unknown status word is kept upper-cased instead of raising `KeyError`.
- jUnit XML: a test case element other than a status (`properties`, ...) no longer raises `KeyError`.
- Baseline lists: a blank line no longer adds an empty test to an unnamed class.
- A `--config-file` that doesn't exist is reported as an error (exit code 1) instead of a traceback.

## [3.0.0] - 2026-11-24

### Added
- `--xml-time-unit s|ms`: the unit of XML test times, for files whose times are whole seconds (read as
  milliseconds by the guess) or milliseconds with a decimal point.
- `CLAUDE.md` with the project layout and rules (changelog, checks before committing, test tags and
  data, specs, packaging, versioning).
- `-q, --quiet`: print errors only.
- `tests/data/trending/run_{1..4}.log`: four made-up tempest console runs for trending reports (tests in
  every run, tests missing from one run, tests new in runs 3 and 4), with a parser test.
- `examples/`: trending reports of those four runs (detailed and brief) and an errors report of run 4,
  made with `tparser`.
- Dependabot (`.github/dependabot.yml`): weekly grouped updates for GitHub Actions and `uv.lock`.
- The `log` format reads the stestr / subunit-trace console layout of `tempest run`
  (`{0} tempest....test_x [1.5s] ... ok`): statuses, times, skip reasons, `Captured traceback:` sections,
  the `-f` failure list, `Totals` and the `stestr --slowest` table. CI timestamp prefixes
  (`2026-01-01 10:00:00.123456 | host | `) are removed from every line. Sample: `tests/data/stestr.log`.
- An own CSV export imports every run, not only the first column: runs are dated from the header,
  named after their files (`-d` exports) and the baseline column comes back as the `required` run.
  Options are split back from the test name, and messages keep their quotes and commas.
- `--html-layout grid`: the trending report laid out with CSS grid (every row a grid of one shared
  column template; offscreen classes skipped with `content-visibility`, so 6000 tests open in a quarter
  of a second): sticky header, class rows and name column, dark mode from the system, classes and times
  hidden by CSS `:has()`. `table` stays the default. Example: `examples/trending_report_grid.html`.
- Grid report: a colour scheme switch next to the title (small system / light / dark icons); the choice
  is kept in the browser.
- `--html-layout grid` also applies to the errors report (`-e`): each message is a collapsible
  `<details>` group with its test count, tests and times, a filter and **Expand all** / **Collapse
  all**; same colours and theme switch (shared `templates/grid_base.html`). Example:
  `examples/errors_report_run_4_grid.html`.
- `.gitignore` no longer ignores `tempest_parser/templates/*.html`: the wheel is built from the files
  git tracks, so an ignored new template was left out.
- Type annotations on the whole package, checked with `mypy --strict`; the wheel ships `py.typed`, so
  code that imports `tempest_parser` gets the types.
- Trending report: test times under each status (the run's slowest in bold) and each class's total
  time per run in the class rows; a **Times** box hides them.
- Trending report: a filter bar to search class and test names and to show only tests that failed in
  any run, failed in the last run, or changed status (inline script, no external files).
- `-V, --version`: prints the installed version.
- CI runs the tests on Windows too (Python 3.11–3.15), so the "OS Independent" classifier is checked.
- Checks: ruff import order, bugbear and simplify rules (`I`, `B`, `SIM`); mypy on `tempest_parser`
  (`uv run mypy`, in the lint job); coverage of the smoke and functional tests together, failing CI
  under 90% (`pytest-cov`, `fail_under` in `pyproject.toml`).
- `-j, --json-file`: a JSON summary of the runs (name, file, ISO date, counts per status, time) for CI
  pipelines.
- `--fail-on STATUS` (repeatable): exit with code 3 when any run has a test with that status, after the
  reports are written; the matching tests are logged.
- `--run-name NAME` and `--run-date DATE` (ISO 8601, UTC unless an offset is given) name and date the run
  of a single file or stdin instead of the file name and modification time.

### Changed
- README: an **Example reports** section with screenshots (`examples/screenshots/`) and links to view
  each example report; PyPI upload is on from 3.0.0 (repository variable `PYPI_PUBLISH`).
- `TestsManager.split_test_name` is one regular expression instead of a branch per name style
  (tempest, plugins, cvp_checks, unittest2, setUpClass); every baseline test name splits as before.
- Importers' `parse()` methods all return `None` (the XML importer returned `True`, the JSON and CSV
  ones the number of tests); the HTML report base classes are merged into one `_HTMLReport`.
- `setup.py`: requires Python 3.10+, classifiers for 3.10–3.13, `Apache-2.0` license expression, project
  URLs and a description that lists every input format; the empty `data_files` are gone.
- `README.md`: CI badges, a status note and a Project status table; links are absolute for PyPI.
- `-f` takes only the known formats; an unknown value now exits with code 2 and the argparse usage message
  (was 1).
- Progress and summaries go through `logging` (stdout, `Error:`/`Warning:` prefixes) instead of `print`;
  the `log` parser's debug dump of parsed objects is gone from the normal output.
- CSV report is written with `csv.writer`: fields are quoted as needed, so `"`, commas and line breaks in
  messages survive (they used to be replaced with `'`). The header always has a required/added column, so
  it lines up with the rows.
- Test lookup in `TestsManager` uses an index per class instead of a linear scan; importing many large runs
  of one class is about 10× faster. Result dicts are built directly instead of deep-copied from templates.
- Python 2 leftovers removed (`six` dependency, `__future__` imports, `utils/file.py`).
- GitHub Actions bumped by Dependabot: `actions/checkout` v7, `actions/setup-python` v7,
  `astral-sh/setup-uv` v10.4.0, `actions/upload-artifact` v7 and `actions/download-artifact` v8 (an
  artifact whose hash doesn't match now fails the release instead of a warning).
- Requires Python 3.11+ (was 3.10+): Python 3.10 reached end of life in October 2026 and gets no more
  security fixes. CI tests 3.11–3.15 and builds, bumps and releases on 3.15; classifiers list 3.11–3.15.
- ruff checks pyupgrade rules (`UP`) against Python 3.11: f-strings, `super()`, `datetime.UTC`.
- Packaging moved from `setup.py`, `MANIFEST.in` and the requirements files to `pyproject.toml` (PEP 621
  metadata, PEP 639 license, PEP 735 dependency groups `test`, `lint`, `release`, `dev`). The version is
  read from the `v*` git tag by setuptools-scm; untagged commits build as `X.Y.Z.devN+g<sha>`.
- `scripts/version.sh` compares tags with `changelog.md` only; `setup` and `set` are gone, and
  `check <tag>` now needs a `changelog.md` section for the tag. **Bump version** no longer commits a
  version into the source; **Release** compares the built package's version with the tag (PEP 440 form).
- CI installs with uv from the new `uv.lock` (`uv sync --locked`) instead of pip, and the lint job runs
  actionlint.
- Results are dataclasses (`manager/models.py`: `Result`, `Case`, `Execution`, `Summary`) instead of
  dicts; `manager/structs.py` is gone. Times are stored as float seconds and run dates as UTC
  `datetime`s; the reports format them. Reports (`HTMLTrendingReport`, `HTMLErrorsReport`,
  `ReportToFile`) now take the `TestsManager` instead of `get_tests_list()`, which is removed.
- `const.py` defines `Status`, `Column` (report summary columns) and `InputFormat` enums instead of
  numbered constants and label dicts.
- Every run is dated by its file's modification time in UTC and shown as `dd/mm/YYYY HH:MM GMT`. `log`
  runs had no `GMT` and were ordered by the file's change time; the `required` column used the baseline
  list's change time.
- Summaries are counted in one pass over the tests (`TestsManager.summarize()`, report totals); the
  `log` parser prints the summary of its own run only, not of every run imported so far. Unused helpers
  (`get_time_for_class`, `get_totals_as_string_for_class`, `is_test_has_errors`) are removed and
  `is_class_has_errors` is now `class_has_errors`.
- Trending report: result cells are built and escaped in the reporter instead of cell by cell in the
  template, and reports are written to the file as they are rendered. For 10 runs × 3000 tests rendering
  takes 0.33 s instead of 0.72 s (detailed) and 0.20 s instead of 0.48 s, the files are about 18% smaller
  and the page is no longer held in memory. Traces in detailed reports are folded in `<details>`
  elements and keep their line breaks (they ran together in one block).
- The `log` parser reads the log line by line with regular expressions instead of splitting it into
  blank-line separated sections (`parser_strings.py` and `TestsManager.split_test_name_from_speed` are
  gone). It accepts any dotted class name (plugins), any upper-case status (`ERROR`), `FAIL: `/`ERROR: `
  failure heads and logs without a `Ran N tests` line. Failure messages keep their `"` and commas (they
  were replaced with `'` and spaces), and traces no longer end with an extra blank line.
- XML `time` attributes are read as seconds when any of them in the file has a decimal point, as jUnit
  writes them; files with whole numbers only are still read as milliseconds (they were always divided
  by 1000).

### Fixed
- Test ids: dots inside the options (`test_x[id-1](1.5)`) no longer cut the class name there; `[]` gives
  no tags instead of one empty tag; a bare `tempest` id no longer raises `IndexError`; unittest2 ids
  follow `raw_names` (`r_xml`).
- `k8s_slow_extract` (raw XML from k8s): a "not to have occurred" failure no longer raises `TypeError`
  (the line was added as bytes); found by the type check.
- Input files, piped text and the config file are read as UTF-8, and reports are written as UTF-8. With
  a non-UTF-8 locale (Windows before Python 3.15, an ASCII locale) a non-ASCII test name or message
  stopped the import with `UnicodeDecodeError`, or the report with `UnicodeEncodeError`. Console output
  escapes characters the console can't show instead of failing.
- A subunit run is named after its file (`<stdin>` for a pipe); the date was appended to the name
  without a separator, so the detailed reports showed only the date's tail as the file name.
- `log`: a failure trace line starting with `tempest.` (an exception name) no longer starts a new failure
  block, and `setUpClass` failure details are stored on the class's first test (they were dropped with a
  "Test not found" warning).
- The wheel no longer installs a top-level `tests` package (the 0.3.0 wheel on the GitHub release does).
- `--force-single` also works for `.xml` files read as tempest XML (it applied only to `-f r_xml`).
- **Release** checksums use `sha256sum -- *` (shellcheck SC2035), which failed the actionlint step in CI.
  The `lint` group installs `shellcheck-py`, so `uv run actionlint` checks workflow scripts locally too.
- `markupsafe`, imported by the reports, is now a declared dependency (it came only through Jinja2), and
  every dependency has a minimum version. Unused test tools (`mock`, `pytest-html`, `coverage`,
  `pytest-cov`) are no longer installed.

### Security
- HTML reports use Jinja2 autoescaping: test names, classes, run names, messages and traces can no longer
  inject markup. Escaping no longer copies the whole result set first.

## [0.3.0] - 2026-11-23

### Added
- GitHub workflows: **Tests** (lint, package and version checks, smoke and functional tests on
  ubuntu/macOS with Python 3.10–3.13, integration against the built wheel), **Version tracking**,
  **Bump version** and **Release** (GitHub release with changelog notes; optional PyPI upload behind the
  `PYPI_PUBLISH` repository variable).
- `scripts/version.sh notes <version>` prints a changelog section for release notes.
- `scripts/version.sh`: tag-based versioning helper (current, next and highest version, SemVer compare,
  writes `setup.py` and releases the changelog's Unreleased section), with tests. Tag `v0.2.81` back-filled
  on the commit that was published to PyPI as 0.2.81.
- Test suite in `tests/` with one tag per test from its folder: `smoke` (the `tparser` command end to end),
  `functional` (importers, log parser, test manager, reports, config) and `integration` (the built wheel,
  installed and run). Made-up sample inputs for every format in `tests/data/`.
- `pyproject.toml` with pytest and ruff settings; `scripts/check-test-tags.py`.
- `documents/` with the CI plan (`plan.md`) and the specification (`specs.md`).

### Changed
- A folder given without `-f` detects each file's format from its extension and skips unsupported files.
- An unsupported `-f` value stops the run with exit code 1.
- `README.md` is the only README and the package's long description.

### Fixed
- CSV input crashed (`status_filters` argument) and dropped the first test row.
- Rally JSON and `.log` input crashed on Python 3.
- `--omit-status` had no effect for `.log` and subunit input.
- Subunit `error` and `uxsuccess` statuses crashed the import; test times are now stored as `"<seconds>s"`.
- `-i` together with `-r` crashed (baseline results had no message; run times of mixed types).
- Tests first seen in a run lost their UUID and options, so the same test from two runs became two rows.
- Test tags were never stored.
- HTML reports escaped messages in the shared results: a second report double-escaped them and the CSV
  report got HTML entities.
- Double quotes in failure and skip messages broke the CSV report.
- `import cgi` in the reporter, which fails on Python 3.13.

## [0.2.81] - 2021-04-27

### Fixed
- Escaping in the trending report.

[Unreleased]: https://github.com/savex/tempest-parser/compare/v3.5.1...HEAD
[3.5.1]: https://github.com/savex/tempest-parser/releases/tag/v3.5.1
[3.5.0]: https://github.com/savex/tempest-parser/releases/tag/v3.5.0
[3.1.0]: https://github.com/savex/tempest-parser/releases/tag/v3.1.0
[3.0.0]: https://github.com/savex/tempest-parser/releases/tag/v3.0.0
[0.3.0]: https://github.com/savex/tempest-parser/releases/tag/v0.3.0
[0.2.81]: https://github.com/savex/tempest-parser/releases/tag/v0.2.81
