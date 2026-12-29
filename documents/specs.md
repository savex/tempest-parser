# tempest-parser: specification

Describes how the tool behaves (written for version 0.2.81 with the phase 1 fixes from
[plan.md](plan.md), kept up to date since). Known limitations are listed in section 8. The tests in `tests/` check this behaviour.

## 1. Purpose

`tparser` imports test results from one or more runs (OpenStack Tempest, pytest, Rally, k8s conformance,
subunit), matches the tests by class, name and options across runs, and writes reports to follow results over
time:

- **Trending report** (HTML): every test against every run.
- **Errors report** (HTML): unique failure, error and skip messages of one run, or of several runs with
  the last run's failures marked new or recurring and the fixed ones listed.
- **CSV**: the same matrix as the trending report.

## 2. Command line

```
tparser [options] [inputfile]
```

`inputfile` is a file, a folder or, when omitted, stdin.

| Option | Meaning |
|---|---|
| `-f, --input-format FMT` | Input format (section 3). Detected from the file extension when not set; stdin defaults to `subunit`. |
| `-r, --html-trending-filename F` | Write the trending report to `F`. |
| `--xml-time-unit U` | Unit of XML `time` attributes, `s` or `ms`, instead of the guess (section 3). |
| `--html-layout L` | Layout of the HTML reports (trending and errors): `grid` or `table` (section 6). Without it: the environment variable `TPARSER_HTML_LAYOUT`, else the config key `default_html_layout`, else `grid`. An unknown value in the variable or the config is an error (exit code 1) naming where it came from. |
| `-e, --html-errors-filename F` | Write the errors report to `F`, of a single file or of a folder of runs (section 6). |
| `--errors-view V` | How the errors report first shows its groups: `message` (the default), `exception` or `service` (section 6). |
| `--errors-json F` | Write the errors report's groups as JSON (section 6) to `F`; works without `-e`. |
| `--known-issues FILE` | Known issues for the errors report and `--fail-on-unknown` (section 6). Without it: the config key `known_issues`, else none. A missing file or a bad line is an error (exit code 1); the message names the file and the line. |
| `--fail-on-unknown` | Exit with code `3` when a `FAIL` or `ERROR` group of the last run (by date) matches no known issue (all of them without a known issues file). Each such group is logged as a warning. Works without `-e`; with `--fail-on` the exit code is `3` when either finds something. |
| `-c, --csv-file F` | Write the CSV report to `F`. |
| `-j, --json-file F` | Write the JSON summary (section 6) to `F`. |
| `--fail-on S` | Exit with code `3` when a result in any run (not the `required` list) has status `S` (upper-cased). Can be repeated. Results left out with `--omit-status` don't count. The reports are written first; each matching result is logged as a warning. |
| `-d, --detailed` | Add a messages/traceback column. Default from config `default_detailed`. |
| `-i, --include-required` | Preload the baseline test list (config `default_test_list`) as a `required` column. Ignored with `-e`. |
| `--omit-status S` | Leave tests with status `S` out of the reports. Can be repeated. |
| `--force-single` | Treat every file in a folder as one run, named after the folder. |
| `--run-name NAME` | Name the run `NAME` instead of after its file. Single file or stdin only. |
| `--run-date DATE` | Date the run `DATE` (ISO 8601, e.g. `2026-11-23` or `2026-11-23T14:30+02:00`; UTC when no offset is given) instead of by the file's modification time. Single file or stdin only. |
| `--config-file F` | Use config file `F` (absolute path) instead of the packaged one. |
| `-q, --quiet` | Print errors only. |
| `-V, --version` | Print `tparser <version>` (the installed package's version) and exit. |

Progress goes to stdout through `logging`; errors start with `Error:`.

Exit codes: `0` on success; `1` for a missing path, an unsupported extension, a folder given with
`--run-name` or `--run-date`, a bad config, a missing or bad known issues file, or an unexpected pipe; `2`
for invalid arguments, including an unknown `-f` value or a `--run-date` that is not ISO 8601 (usage is
printed); `3` when `--fail-on` finds a result with one of its statuses or `--fail-on-unknown` finds a
failure that matches no known issue.

## 3. Input formats

| `-f` value | Extension | Source | Importer |
|---|---|---|---|
| `log` | `.log` | Tempest/testr console output (see below) | `TempestLogParser` |
| `t_xml` | `.xml` | subunit/Tempest jUnit XML (v4 schema supported); names split into class, test, UUID and options | `XMLImporter` |
| `r_xml` | — | Raw jUnit XML (k8s conformance, pytest); names used as is | `RawXMLImporter` |
| `json` | `.json` | Rally JSON export | `JSONImporter` |
| `csv` | `.csv` | Own CSV export (a `Class` row before the tests) or xunit CSV (rows starting with `tempest.`) | `CSVImporter` |
| `subunit` | `.subunit` | Subunit v2 stream | `SubunitImporter` |

- In a folder, files are read in name order. With `-f`, only files whose extension matches the format are
  read; without it, each file's format is detected from its extension. Other files are skipped with a message.
- Each file is one run. The run is named after the file (stdin: `<stdin>`), and its date is the file's
  modification time (UTC, shown as `dd/mm/YYYY HH:MM GMT`). The `log` format, stdin and the baseline list
  (`required` run) are dated the same way; a stream without a file is dated now. `--run-name` and
  `--run-date` replace both for a single input.
- XML `time` attributes are seconds when any test case's time in the file has a decimal point; a file with
  whole numbers only is read as milliseconds. `--xml-time-unit s` or `ms` sets the unit instead of this
  guess, for every XML input.
- The `log` parser reads the console log line by line (`parser/tempest_log_parser.py`): a dotted class name
  on its own line (`tempest.…`, plugin and other packages too), indented test lines
  `test_name[id-…,tags](options)  RESULT  time` with any upper-case status, `setUpClass (Class) RESULT`
  (the class name may wrap to the next line), a `Slowest N tests took …` block up to a blank line, failure
  blocks (`====` line, head with optional `FAIL: `/`ERROR: ` prefix, `----` line, trace up to the next
  `====` or `Ran N tests`) and the `Ran …` summary. The failure trace is stored as is; its `Details:` lines
  are the message. Other lines are ignored. Several runs in one log import as one run; a log without a
  `Ran` line is imported too.
- It also reads the stestr / subunit-trace layout that `tempest run` prints, mixed with the above if need
  be: `{N} class.test_name[tags](options) [1.5s] ... ok|FAILED|SKIPPED: reason` (`xfail` → `X_FAIL`,
  `uxsuccess` → `X_OK`, other words upper-cased), the `Captured traceback:` attachments under a failed
  test (the trace, without the 4-space indent; other attachments are dropped when there is a traceback),
  the `Failed N tests - output below:` list, the `Totals` summary (`Ran: N tests in …`) and the
  `Slowest Tests:` table of `stestr --slowest`. A skip reason becomes the message. Test ids are split
  as in section 4.
- A CI timestamp prefix on every line (`2026-01-01 10:00:00.123456 | `, with an optional `host | `, as in
  Zuul job output) is removed first.
- An own CSV export imports every run column. Each run is dated from its header cell (else the file's
  modification time) and named after the file name column of a `-d` export, else after the CSV file
  (`<csv> #N` when it holds several runs; a single run keeps the CSV's name). Repeated file names get
  ` #N`. When the third header cell is a date, the `R` rows become the `required` run. Test names
  `test_x(options)` are split back into name and options. The `-d` cell becomes the message (for `FAIL`
  it is the message and the trace together). `--run-name` names a single-run CSV; `--run-date` dates
  every run.
- XML failures are recognised as k8s errors (Go error types, `k8s.io`, klog timestamps) or pytest errors
  (`E ` lines), and the main message is taken out of the traceback.

## 4. Test identity and statuses

A test is identified by **class name**, **test name**, **UUID** (`[id-...]`) and **options** (tags in
brackets). With raw names (`r_xml`) the full name is used as is.

Test ids are split by `manager/names.py` (`parse_test_id` → `TestId`), the same way for every format:
`package.module.Class.test_name[tags](options)`, where the class is dotted words, the test name the last
dotted part (no brackets, parentheses or spaces), and the tags and options are optional; the UUID is the
last `id-…` tag and the other tags are kept. `setUpClass (Class)` / `tearDownClass (Class)` name a class
fixture, and a `unittest2.a.b.` prefix is dropped. Baseline lists, XML, Rally JSON and subunit only take
tempest, cvp_checks and tempest plugin packages (`*_tempest_plugin`, `*_tempest_tests`); the `log` parser
takes any package. A baseline list's blank lines are skipped.

| Status | Meaning |
|---|---|
| `OK` | Passed |
| `FAIL` | Failed |
| `ERROR` | Error (`error`, `system-err` in XML) |
| `SKIP` | Skipped |
| `X_FAIL` / `X_OK` | Expected failure / unexpected success (Rally, CSV) |
| `R` | Listed in the baseline (`required`) but not run |

The statuses are `const.Status`. Every importer reads result words with `Status.parse`, ignoring case:
`ok`/`success` → `OK`; `fail`/`failed`/`failure` → `FAIL`; `error`/`system-err` → `ERROR`;
`skip`/`skipped` → `SKIP`; `xfail` → `X_FAIL`; `uxsuccess`/`usuccess` → `X_OK`. Any other word is kept
upper-cased, so results keep the status as a plain string and values that aren't listed still pass
through. In XML only the `skipped`, `failure`, `error` and `system-err` elements of a test case set its
status; other elements (`properties`, ...) are ignored. Each result also records the time (seconds, or none), the
slowest-test flag, a setup-failure flag, the message and the trace.

## 5. Data model

`TestsManager` holds the results as dataclasses (`manager/models.py`):

- `tests`: `{class_name: [Case]}`; a `Case` has `test_name`, `uuid`, `test_options`, `tags` and
  `results: {execution_name: Result}`. A `Result` has `result`, `time` (float seconds or `None`),
  `message`, `trace`, `slowest` and `setup_fail`.
- `executions`: `{execution_name: Execution}`; an `Execution` has the `name` and the `date` (UTC
  `datetime`). Runs are ordered by date; runs with the same date keep the order they were imported in.
- `summarize()` counts total, OK, FAIL, ERROR, SKIP and time for every run in one pass over the tests.

The baseline run is the execution named `required` (`const.REQUIRED_RUN`). Reports take the
`TestsManager` and only read it.

## 6. Reports

HTML reports come in two layouts: `grid` (the default since 3.5.0) and `table`, for browsers without the
CSS the grid layout needs or for people who prefer tables. Both take their colours from
`templates/_colors.html`, one table of light and dark values, and show the same legend. The grid layout
uses `light-dark()` and a theme switch; the table layout uses the light values with a
`prefers-color-scheme: dark` override and no `:has()`, layers or nesting. Grid reports end with the line
"Old browser? Use `--html-layout table`".

- **Trending, table layout** (`--html-layout table`, `templates/tempest_trending_report.html`): classes and tests as rows, runs as columns ordered
  by date, with per-run totals. `-d` adds a notes column per run: the message, then the trace folded in a
  `<details>` element (`<pre>`, line breaks kept). The result cells of each row are built and escaped in
  the reporter (`markupsafe.escape`) and the page is written as it is rendered (`generate()`), so the
  whole report is never held in memory. A filter bar above the table (shown by an inline script; without
  scripts every test is listed) narrows the rows by words in the class and test name, and to tests that
  failed (`FAIL`/`ERROR`) in any run, failed in the last run, or changed status between the runs they ran
  in. Rows carry these as `data-flags` letters `f`, `l`, `c`, computed in the reporter; class rows hide
  when none of their tests show. The totals stay those of all tests.
- In both trending layouts, detailed reports add a `title` to `FAIL` and `ERROR` cells with a message.
  Hovering shows the errors report's main message and any separate details. Line breaks and literal
  `\n` in the hint display as newlines. Brief reports omit the hints.
- Each result cell shows the test's time under its status (`1.50s`, `2m 05s`, `1h 02m`; nothing when the
  input has no time), in bold for the run's slowest tests. Class rows show each run's total time of the
  class's tests. The filter bar's **Times** box hides and shows the times.
- **Trending, grid layout** (the default, `templates/tempest_trending_grid.html`): the same
  rows, cells, filters and times as the table, built from `<div>` elements with ARIA roles (`table`,
  `rowgroup`, `row`, `columnheader`, `cell`). One column template (`--cols`, from the number of runs
  `--runs`, fixed track sizes) is shared by every row, and each row is a grid of it; each class is a
  `<section>` holding its class row and tests, with `content-visibility: auto`, so offscreen classes are
  not laid out. (Rows as a `subgrid` of one grid were tried: seconds to lay out thousands of tests, and
  `content-visibility` turns `subgrid` off.) The summary's label rows are a row `subgrid`. The column
  header row and the class rows stick to the top and the number and name columns to the left while scrolling. CSS `:has()` hides the classes whose tests are all filtered
  out and, with the **Times** box unticked, the times; the script only marks rows `hidden`. Colours follow
  the system light or dark scheme (`light-dark()`), or the theme switch next to the title: three icon
  radios (system, light, dark) that set `color-scheme` through CSS `:has()`, so they work without
  scripts; a script remembers the choice in the browser's `localStorage` (key `tparser-theme`) and
  restores it before the report is drawn. Needs a browser with `subgrid`, `:has()`, `light-dark()` and
  CSS nesting (browsers from 2024 on). Printing drops the scrolling, the sticky parts and the switch, in
  light colours.
- **Errors, table layout** (`--html-layout table`, `templates/tempest_errors_report.html`): `FAIL`, `ERROR`
  and `SKIP` results of the runs, in three sections (fails, errors, skips), grouped by the key of their
  main message (`reports/errors.py`, `group_by_message`); the groups with the most tests come first,
  then by key. The trace is read from after its `failure:` text, if any. Its lines are those that aren't
  blank and don't start with whitespace or `Trace`; a `Details:` line gives the details. The main
  message is the last such line that is an exception line (a dotted name, `: ` and text) when the
  result's message is empty, starts with `Details:` or starts with `Trace` (then it is read as the
  trace); else the result's message; else the lines joined with `, ` up to the first `:`; with neither
  such lines nor a `Details:` line it is `No reason given` for a skip and `Fail message can't be
  extracted` otherwise. The key is the main message with, in this order, uuids (`<uuid>`), `0x` hex
  and 32-digit hex ids (`<id>`), IPv4 addresses with an optional prefix length (`<ip>`), text in single
  or double quotes (`'<name>'`, `"<name>"`) and whole numbers or decimals (`<N>`) replaced
  (`KEY_PATTERNS`); IPv6 addresses are not replaced. A group shows its key and, when it differs, the
  first test's main message as an example. Each group has the anchor `<kind>-<8 hex digits>` (`fail`,
  `error` or `skip`, then the start of the key's SHA-1; `-2`, `-3`, ... if two keys start alike), so a
  report of the same input keeps its anchors, and a `#` link to it; opening the report at that anchor
  opens the group (a short script). Each test shows its class, name and options, uuid, time (in bold
  for the run's slowest tests), its `Details:` text and the other such lines, one per line, and its
  whole trace folded in a `<details>` element. Each message is a `<details>` group (closed at first)
  that opens to a table of its tests. The report starts with each run's file name, date and counts
  (passed, failed, errors, skipped; `TestsManager.summarize`) and, when there are failures, how many
  of the `FAIL` and `ERROR` tests of the report the three largest fail and error groups hold
  (`top_share`). With `--errors-view exception` or `service` the groups of each section come under a
  heading per category (`categorize`): the exception type is the last part of the example's
  exception name (`NotFound`; `Other` without an exception line or for `Details:`); the service of a
  test is the package part after the top package and `api` (`tempest.api.compute...` -> `compute`,
  `tempest.scenario...` -> `scenario`; the top package when that part is a test module, `Other`
  without a package), and a group's service is that of most of its tests (ties: by name).
  Categories with the most tests come first, then by name, `Other` last.
- **Errors, several runs** (both layouts; `-e` with a folder): the groups take the results of every run
  in date order, each group lists the file names of its runs and each test shows its run's file name.
  Each `FAIL` or `ERROR` of the last run is marked **new** when the test had neither in the run before,
  else **recurring**. A **Fixed** section (anchors `fixed-...`) groups the tests that had `FAIL` or
  `ERROR` in the run before and `OK` in the last run, by their message in the run before. With one run
  there are no marks, run names or Fixed section.
- **Known issues** (`--known-issues`, `reports/known_issues.py`): one issue per line, a regular
  expression, optionally a tab and a link; blank lines and lines starting with `#` are skipped. A fail
  or error group is **known** when an issue's pattern is found (`re.search`) in its key or its example
  (the first such issue wins) and shows the issue's link, as a link only for `http://` and `https://`;
  else it is marked **unknown**. Skips and fixed groups aren't matched. Without a known issues file
  there are no such marks.
- **Errors, grid layout** (the default, `templates/tempest_errors_grid.html`): the same groups.
  Under the run's file name and date, links jump to the fails, errors and skips sections, whose titles stick
  to the top. Each message is a `<details>` group (closed at first) whose summary row shows the
  key, its example, its number of tests and its link; open, it lists each test (class, name and
  options, the `Details:` line, the other trace lines and the folded trace) with its time, in bold for
  the run's slowest tests. A link to a group opens it. The groups
  open and close without scripts; a script adds a filter by words in the message and test name
  (matching groups open, groups with no match hide through CSS `:has()`; so do category headings
  without a group left), **Expand all** / **Collapse all** buttons and a **Group by** switch
  (message, exception type, service; it starts on `--errors-view`) that moves the groups under
  their category headings in the page, in the order the report gives in each section's JSON
  (`<script type="application/json" class="views">`). Each group has a re-run list: its tests'
  patterns (`data-rerun`), one per test, `^class\.name(\[.*\])?(options)$` escaped, which find the test's
  id whatever its tags, for `stestr run --include-list` (or `tempest run --include-list`); the script
  adds **Copy re-run list** (clipboard) and **Download re-run list** (`<anchor>.txt`, made in the
  page). A section without groups says `None`. Groups are laid out with
  `content-visibility: auto`. Colours, the theme switch and printing are those of the grid trending
  report; both extend `templates/grid_base.html`.
- **CSV** (`csv.writer`, quoted as needed): header `"", "class/test name"`, the required run's date or
  `Required vs Added`, then each run's date (plus its file name with `-d`). Each class has a
  `Class,<name>` row, followed by one row per test: number, name with options, `R`/`A` (or the required
  result), then per run its result (plus, with `-d`, the message, and the trace for `FAIL`).
- **JSON summary** (`reports/json_reporter.py`): `{"runs": [...]}`, runs ordered by date, each with `name`,
  `file`, `date` (ISO 8601, UTC), `total`, `ok`, `fail`, `error`, `skip`, `na` (tests of other runs or the
  baseline list that this run doesn't have), `added` (tests of this run that aren't in the baseline list;
  all of them without `-i`), `time` (seconds) and `statuses` (count of every status found). The
  `required` list is left out. The HTML trending reports show the same counts (`TestsManager.summarize`).
- **Errors JSON** (`--errors-json`, `reports/errors_json.py`): `{"runs": [...], "top3": {...},
  "groups": [...]}`. Runs (date order) have `name`, `file`, `date`, `ok`, `fail`, `error` and `skip`;
  `top3` has `covered` and `total` (as in the report). Groups come in report order by kind (`fail`,
  `error`, `skip`, `fixed`), each with `kind`, `key`, `example`, `anchor`, `exception`, `service`,
  `runs` (file names), `known` (true or false for fail and error groups with known issues, else null),
  `issue` (`pattern`, `link`, `line`, or null) and `tests`: `class`, `name`, `options`, `uuid`, `run`
  (file name), `status`, `mark` (`new`, `recurring`, `fixed` or empty), `message`, `time` and `rerun`
  (the re-run pattern).
- HTML reports are rendered with Jinja2 autoescaping; every field from the results is escaped, and line
  breaks in messages become `<br />`. Reports never change the results they are given.

## 7. Configuration

INI file, section `[ParserConfig]`, packaged as `tempest_parser/etc/tempest-parser.conf`:

| Key | Default | Meaning |
|---|---|---|
| `default_test_list` | `res/all_tests_tag_18.list` | Baseline test list for `-i`; relative paths are resolved against the package folder. |
| `default_detailed` | `false` | Default for `-d`. |
| `default_html_layout` | `grid` | Layout of the HTML reports without `--html-layout` or `TPARSER_HTML_LAYOUT`: `grid` or `table`. |
| `known_issues` | (empty: none) | Known issues file without `--known-issues`; a relative path is under the config file's folder. |

Read by `tempest_parser.config.load_config` into a `Config`. A key the file doesn't set keeps its default;
a missing `--config-file` is an error (exit code 1). Booleans are read as `configparser` reads them
(`true`/`false`, `yes`/`no`, `on`/`off`, `1`/`0`, any case); any other value, or an unknown layout, is an
error (exit code 1) naming the key and the value.

The packaged resources are `etc/tempest-parser.conf`, `res/*.list` (baseline lists) and `templates/*.html`
(Jinja2 templates, loaded with `PackageLoader`); `tempest_parser.resources` finds them through
`importlib.resources`.

## 8. Known limitations

None known. (Until 3.0.0: an XML file whose times were all whole numbers was always read as
milliseconds; `--xml-time-unit` now sets the unit.)

## 9. Requirements

- Python 3.11 or newer (`requires-python`); CI tests 3.11–3.15 on Linux and Windows (macOS only by hand for now).
- Input files, piped text (every format but subunit) and the config file are read as UTF-8, and reports
  are written as UTF-8, whatever the locale. Console output escapes characters the console can't show.
- Runtime dependencies (`pyproject.toml`): `jinja2>=3.1`, `markupsafe>=2.1`, `python-subunit>=1.4`,
  `testtools>=2.5`.
- Entry point: `tparser = tempest_parser.tparser:tempest_cli_parser_main`.
