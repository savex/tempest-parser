# Example reports

Rendered by `tparser` from the made-up runs in `tests/data/trending` (4 runs: tests in every run, tests
missing from one run, tests new in runs 3 and 4). Run from the project root to regenerate them:

```bash
tparser -d -r examples/trending_report.html --html-layout table tests/data/trending
```

```bash
tparser -r examples/trending_report_brief.html --html-layout table tests/data/trending
```

```bash
tparser -d -r examples/trending_report_grid.html tests/data/trending
```

```bash
tparser -e examples/errors_report_run_4.html --html-layout table tests/data/trending/run_4.log
```

```bash
tparser -e examples/errors_report_run_4_grid.html tests/data/trending/run_4.log
```

```bash
tparser -e examples/errors_report_trending_grid.html --errors-view service --errors-json examples/errors_trending.json --known-issues examples/known_issues.txt tests/data/trending
```

- `trending_report_grid.html`: all 4 runs side by side, with messages and traces (`-d`), in the CSS grid
  layout (the default).
- `trending_report.html`: the same in the table layout (`--html-layout table`).
- `trending_report_brief.html`: the table layout without messages and traces.
- `errors_report_run_4_grid.html`: unique errors and skips of run 4 (grid layout), under the run's
  counts and the share of failures in the three largest groups.
- `errors_report_run_4.html`: the same in the table layout.
- `errors_report_trending_grid.html`: unique errors of all 4 runs, grouped by service: run 4's
  failures marked new or recurring, the failure fixed in run 4, and the groups marked known or unknown
  by `known_issues.txt`.
- `errors_trending.json`: the same groups as JSON (`--errors-json`).

`screenshots/`: PNG pictures of the trending reports and the errors report of the 4 runs for the
project README, taken with headless Chrome at 1280 px wide (the errors one with its groups open, in
light colours).

The `log` format has no run date, so the dates shown are the files' modification times.
