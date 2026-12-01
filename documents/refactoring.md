# Plan: code refactoring

Make the package easier to change: shorter functions, one place for each rule (statuses, test ids,
counts, package files), and one HTML layout as the default.
Then make the unique errors report better for triage (items 36–47).

Status: **steps 1–9 done** (items 26–47; 3.1.0 released); next: release **3.5.0** with steps 5–9. Items are numbered after the earlier improvement list (1–25, done in 3.0.0).

## Ground rules

- Behaviour stays the same unless an item says otherwise. Where it changes, the item says how, and
  the change goes into `changelog.md` and `documents/specs.md`.
- Each item is its own commit (or a few), with the usual checks: `uv run ruff check .`, `uv run mypy`,
  `uv run pytest`, `uv run python scripts/check-test-tags.py`, and the coverage gate.
- Before a refactor that touches parsing, compare old and new output on every baseline test name
  (`res/*.list`) and every file in `tests/data`, as was done for `split_test_name` (item 25).
- Example reports in `examples/` must come out the same unless the item changes report output; then
  regenerate them (commands in `examples/README.md`).
- Public names used by other code (`TestsManager` methods, importer classes, report classes) keep
  working in 3.1.0 as wrappers that emit a `DeprecationWarning`; 3.5.0 removes them (see Decisions).

## Order

| Step | Items | Why this order |
|---|---|---|
| 1 | 27, 28 | Small, and 29 builds on them |
| 2 | 26, 29 | The two largest functions |
| 3 | 30, 31 | Report code, independent of steps 1–2 |
| 4 | 33, 34, 35 | CLI and configuration; then release **3.1.0** |
| 5 | 32, removals | Drops the deprecated interfaces and changes the default output (done, unreleased) |
| 6 | 36, 37, 38, 39 | Errors report fixes, small and independent |
| 7 | 40, 41, 43 | Grouping and traces, which change most of the report |
| 8 | 44, 45 | Triage across runs and known issues: new options |
| 9 | 42, 46, 47 | Extra views and outputs, in any order; then release **3.5.0** with steps 5–9 |

Steps 5–9 ship together as **3.5.0** (decided after 3.1.0; the plan first had 3.5.0 for step 5 and 4.x
releases for the errors report). Nothing is released between 3.1.0 and 3.5.0, so `master` stays
releasable only once step 9 is done.

## J. Importers and the data model

### 26. Split `XMLImporter.parse` — done

`manager/importers.py`: 118 lines, 19 branches. It reads the suites, cleans class names, splits test
names and works out the message and trace for four kinds of failure (several tracebacks, k8s,
pytest, plain).

- Move the failure handling into `_failure(reason) -> tuple[str, str]` (message, trace), with the k8s
  and pytest helpers (`_is_k8s_error`, `k8s_slow_extract`, `_detect_pytest_errors`,
  `_parse_pytest_error`) next to it. `parse` becomes a short loop over test cases.
- Drop the commented-out code and the `_underscore` local names.
- Done when: `parse` is under 40 lines; each failure kind has a functional test of `_failure` on its
  own; XML imports of `tests/data` give the same results as before.

### 27. One status table — done

Input words are mapped to `Status` in four places: `_error_status_map` (XML), `_rally_status_map`
(JSON and CSV), `TParserResult._parse_status` (subunit) and `_STATUS` in the log parser.

- Add `Status.parse(text: str) -> str` in `const.py`: one table of known words (`ok`, `success`,
  `fail`, `failed`, `skip`, `skipped`, `error`, `xfail`, `uxsuccess`, `usuccess`, ...), case-insensitive;
  unknown words upper-cased, as the log parser does now.
- Every importer uses it.
- Behaviour change: an unknown word in Rally JSON or CSV no longer raises `KeyError`; it is kept
  upper-cased. Say so in the changelog.
- Done when: the four tables are gone; a parametrized test covers each word.

### 28. One test-id parser — done

`split_test_id` (log parser) and `TestsManager.split_test_name` do the same job with two regexes.

- New module `manager/names.py` with a frozen `TestId` dataclass (class, name, uuid, options, tags)
  and one `parse_test_id(text, raw=False) -> TestId | None`.
- `split_test_name` and `split_test_id` become deprecated wrappers in 3.1.0 and go in 3.5.0.
- Done when: both old functions give the same results as before on the baseline lists and
  `tests/data` (comparison script as in item 25); the log parser and importers use `TestId`.

### 29. Slimmer `add_result_for_test` — done

11 parameters, including the `class_name_short` and `test_name_bare` switches; the setUpClass case
and the lookup are repeated in `add_fail_data_for_test`.

- Both methods take a `TestId` (item 28); the switches move into one private
  `_find(test_id, short=False, bare=False) -> tuple[str, int]` (full class name, index or -1).
- The setUpClass / tearDownClass case gets its own method, `_add_setup_result`.
- The old signatures stay as deprecated wrappers in 3.1.0 and go in 3.5.0.
- Done when: neither method repeats the other's code; the randomized lookup test
  (`test_lookup_index_matches_linear_scan`) still passes.

## K. Reports

### 30. Errors grouping out of the reporter — done

`HTMLErrorsReport._extend_data` (66 lines) picks each failure's main message, `Details:` line and
extra lines while building template data.

- New function in `reports/errors.py`: `group_by_message(tm, runs) -> ErrorGroups` (fails and skips,
  each `{message: [entry]}`), with a small dataclass per entry instead of `dataclasses.asdict` dicts.
- Both errors templates read `fails` and `skips`; the misspelled `uniqie_fails` goes.
- Done when: the grouping has functional tests without HTML; the example errors reports are the same.

### 31. One counting pass — done

`_HTMLReport._count_totals` and `TestsManager.summarize` both count statuses per run.

- Add `na` and `added` to `Summary` (`manager/models.py`) and count them in `summarize`.
- The HTML reports use `summarize`; `_count_totals` goes.
- The JSON summary gains `na` (tests of other runs missing from this run) and `added` (tests not in
  the baseline list) for each run; the existing fields stay as they are. Changelog under **Added**,
  `documents/specs.md` section 6 updated.
- Done when: the totals in every example report are the same; a JSON test checks the two new counts.

### 32. Grid is the default HTML layout; table is the fallback — done

Decided: `grid` becomes the default in **3.5.0**; `table` stays as a fallback for old browsers and
for people who prefer it.

- `--html-layout` default changes from `table` to `grid`. `--html-layout table` gives the current
  reports.
- A config key `default_html_layout` (`grid` or `table`) in `etc/tempest-parser.conf`, and an
  environment variable `TPARSER_HTML_LAYOUT` for CI jobs, so a site can keep tables without changing
  every command. Precedence: `--html-layout`, then `TPARSER_HTML_LAYOUT`, then the config key, then
  `grid`. An unknown value in the variable or the config is an error naming where it came from.
- The table templates move onto `grid_base.html`'s colour tokens and legend (no theme switch, no
  `:has()`), so the two layouts stay alike. The errors table drops its own `toggleClassByID` script
  for `<details>` groups, which work in every browser.
- The grid reports end with a short footer line: "Old browser? Use `--html-layout table`".
- Version and docs: a major version because the default output changes. `README.md`,
  `documents/specs.md` (options, section 6, config keys), `examples/` (the default commands now make
  grid reports; the table examples keep `--html-layout table`), changelog under **Changed** with the
  reason.
- Done when: tests check the precedence (option, variable, config, built-in default) and bad values,
  the table layout still renders every report, and the smoke test runs the default command on
  `tests/data/trending`.

## L. CLI and configuration

### 33. Importer registry and options object — done

- `make_importer`'s `if` chain becomes a table `{InputFormat: importer class}`.
- The parameters threaded through `do_parse_file` and `make_importer` (format, force single, status
  filters, run name, run date, XML time unit) become one frozen `ImportOptions` dataclass; importers
  take it instead of keyword arguments.
- The old keyword arguments stay as a deprecated path in 3.1.0 and go in 3.5.0.
- Done when: adding an option touches the parser, `ImportOptions` and the importer that uses it only.

### 34. Package files through `importlib.resources` — done

`pkg_dir` is computed in `tparser.py`, `utils/config.py`, `manager/test_manager.py` and
`reports/reporter.py`.

- One helper, `tempest_parser.resources`, using `importlib.resources.files("tempest_parser")` for the
  templates (Jinja2 `PackageLoader`), `res/*.list` and the config file.
- Done when: no module computes `pkg_dir`; the wheel test still passes from the installed wheel.

### 35. Simpler config reading — done

- `ParserConfigFile` reads booleans with `configparser.getboolean`; values it doesn't know (`yeah`,
  `yup`, `certainly`, `uh-huh`, `t`, `y`) stay accepted in 3.1.0 with a logged warning, and go in
  3.5.0.
- The settings become a frozen dataclass loaded once (`load_config(path) -> Config`); item 32 adds
  `default_html_layout` to it in 3.5.0.
- `utils/` (one module) merges into the package root as `config.py`.
- Done when: config tests cover defaults, a custom file and bad values.

## M. Errors report

Items 36–47 make the unique errors report (`-e`) more useful for triage. They change report output,
so each one regenerates the examples. The grouping lives in `reports/errors.py` (item 30); both
layouts read the same `ErrorGroups`.

### 36. ERROR results in the report — done

`group_by_message` keeps only `FAIL` and `SKIP`, so `ERROR` results (setUpClass failures and the
like) never show, though they often cause other failures.

- Add an `errors` kind to `ErrorGroups` and an **Errors** section between fails and skips, in both
  layouts, with its count in the section links.
- Done when: a functional test groups an `ERROR` result; the examples show the section (empty when
  the run has none).

### 37. Same fields in both layouts — done

The table layout shows neither the test options nor the time; neither layout shows the uuid. The
titles differ ("Tempest Presorted Errors Report", "Errors report").

- Each test shows class, name, options, uuid and time in both layouts; one title, "Errors report".
- Done when: a test renders both layouts from one manager and finds the same fields in each.

### 38. Skip wording and readable trace lines — done

- A skip without a reason is grouped under "No reason given", not "Fail message can't be extracted".
- `trace_additional` keeps its lines (a tuple) instead of joining them with ", "; the templates show
  one line each.
- Done when: `split_message` tests cover both; the examples show the new wording.

### 39. Largest groups first — done

- Groups are sorted by test count (descending), then by message, instead of first-seen order.
- Done when: a functional test checks the order.

### 40. Group messages that differ only in names, ids and numbers — done

A server name, uuid, IP address or timeout in a message splits one cause into many groups.

- A grouping key made from the message with uuids, hex ids, IP addresses, numbers and quoted names
  replaced by placeholders (`<uuid>`, `<ip>`, `<N>`, `'<name>'`); the group shows the key and one real
  message as its example. One table of patterns in `reports/errors.py`.
- Done when: a parametrized test covers each pattern; two messages that differ only in a uuid share
  a group; a message without variable parts keeps its text.

### 41. The exception line as the main message — done

Messages like `Details: {u'message': u'...'}` are a printed Python dict.

- When the trace ends with an exception line (`Name: text`), that line is the main message and the
  `Details:` text the second line; otherwise as now.
- Done when: `split_message` tests cover a trace with and without an exception line.

### 42. Group by exception type or service (optional view) — done

- A switch in the grid layout (and a heading level in the table layout) that groups the message
  groups under their exception type (`TimeoutException`, `NotFound`) or their service (the package
  part of the class: compute, network, identity).
- Done when: the grouping has functional tests; the switch works without reloading the page.

### 43. Folded traces and group links — done

- Each test gets its trace folded in a `<details>` element, as the trending report's `-d` notes.
- Each group gets an anchor made from its key (`#fail-<short hash>`), so a group can be linked.
- Done when: a test finds the trace and a stable anchor; anchors don't change between runs of the
  same input.

### 44. Several runs: new, recurring and fixed — done

`-e` takes a single file only.

- `-e` accepts a folder (or several runs): each group shows the runs it appeared in, and each
  failure of the last run is marked **new** (not in the run before), **recurring** or, for failures
  of the run before that passed now, **fixed** (a section of its own).
- Done when: functional tests cover the three marks on `tests/data/trending`; the smoke test runs `-e`
  on the folder.

### 45. Known issues file — done

- `--known-issues FILE` (and a config key): lines of `pattern<TAB>link`; groups whose key or message
  matches show the link and a **known** mark, others stand out as unknown.
- `--fail-on-unknown`: exit code 3 only when a failure matches no known issue.
- Done when: tests cover matching, the marks, the exit code and a bad pattern (an error naming the
  line).

### 46. Re-run lists — done

- Each group has a button that copies its test ids, and a link that downloads them as a text file
  for `stestr run --load-list` (made in the page from the ids, no server).
- As done: the lines are patterns for `stestr run --include-list`, not ids for `--load-list`, which
  needs exact ids; the importers don't keep every id's tags (`[id-...,smoke]`), and a pattern finds
  the test whatever its tags.
- Done when: the ids in the page are those of the group; the grid layout's script handles both.

### 47. Errors JSON and a run summary — done

- `--errors-json FILE`: the groups with their key, example message, kind, marks and tests, for bug
  trackers and CI dashboards. Documented in `documents/specs.md` section 6.
- The report starts with the run's pass, fail, error and skip counts (from `TestsManager.summarize`)
  and the share of failures covered by the three largest groups.
- Done when: a JSON test checks the structure; the examples show the summary.

## Decisions

- **JSON summary counts (item 31):** yes, `na` and `added` are added.
- **Layout environment variable (item 32):** yes, `TPARSER_HTML_LAYOUT`, between the option and the
  config key.
- **Old interfaces: 3.1.0 warns, 3.5.0 drops** (first planned for 4.0.0). 3.1.0 ships items
  26–31 and 33–35. The interfaces
  they replace keep working as thin wrappers that emit a `DeprecationWarning` naming the
  replacement:
  - `TestsManager.split_test_name` and the log parser's `split_test_id` (item 28);
  - the old `add_result_for_test` / `add_fail_data_for_test` signatures (item 29);
  - the old `do_parse_file` / `make_importer` keyword arguments (item 33);
  - config booleans outside `configparser`'s set, such as `yeah` (item 35; warned through `logging`,
    since a config file is not code).

  Each wrapper has a test that it still works and warns. The changelog lists them under
  **Deprecated**. 3.5.0 removes them all (**Removed**) and makes grid the default (item 32); its
  changelog section starts with a short upgrade note.
