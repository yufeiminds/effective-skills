# sift

`sift` is a local log scanner for small teams. It reads log files from disk,
filters matching lines, and prints a compact summary without sending data to a
remote service.

## Install and run your first scan

You will learn how to install sift and run your first scan.

1. Install sift with the installer script:

   ```sh
   curl -fsSL https://get.sift.example/install.sh | sh
   ```

   You should see `sift installed to ~/.local/bin/sift`.

2. Scan a log directory:

   ```sh
   sift scan ./logs
   ```

   The output prints one line per match and a final count line such as
   `3 matches in 2 files`.

3. Narrow the scan to errors from the last hour:

   ```sh
   sift scan ./logs --level error --since 1h
   ```

   The count line should now show only matching error lines.

## Troubleshooting

If `sift scan` exits with `permission denied`, check that the log files are
readable by your user and fix the file mode with `chmod +r ./logs/app.log`.

If the output has no color, check whether `SIFT_NO_COLOR` is set to `true` in
your shell profile and unset it.

If sift stops on an unusually long line, raise `SIFT_MAX_LINE_BYTES` above the
default `65536` and scan again.

## Commands and flags

| Command | Purpose |
| --- | --- |
| `sift scan <path>` | Scan one file or a directory tree for matching log lines. |
| `sift summarize` | Group the most recent scan results. |
| `sift config` | Print or reset the active configuration file. |

### `sift scan <path>`

| Flag | Default | Description |
| --- | --- | --- |
| `--level` | `info` | Minimum level to include (`error`, `warn`, `info`, `debug`). |
| `--since` | `24h` | Only include lines newer than this duration. |
| `--format` | `text` | Output format (`text` or `json`). |
| `--follow` | `false` | Keep scanning as new lines are appended. |

### `sift summarize`

| Flag | Default | Description |
| --- | --- | --- |
| `--top` | `10` | Number of groups to show. |
| `--by` | `level` | Grouping key (`level` or `source`). |
| `--json` | `false` | Emit the summary as JSON. |

### `sift config`

| Flag | Default | Description |
| --- | --- | --- |
| `--path` | `~/.config/sift/config.toml` | Configuration file to read or write. |
| `--reset` | `false` | Rewrite the configuration file with defaults. |

### Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `SIFT_HOME` | `~/.config/sift` | Directory holding sift configuration and state. |
| `SIFT_LOG_LEVEL` | `warn` | Diagnostic verbosity for sift itself. |
| `SIFT_NO_COLOR` | `false` | Disable ANSI color in terminal output. |
| `SIFT_MAX_LINE_BYTES` | `65536` | Maximum bytes read from a single log line. |

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Scan completed and matched at least one line. |
| `1` | Runtime error, such as an unreadable file. |
| `2` | Invalid command line usage. |
| `3` | Scan completed with no matches. |

## Why sift is built this way

sift is deliberately local-first: log lines can contain tokens and customer
identifiers, so the default path never uploads raw data. The scanner streams
each file instead of building an index. That trades slower repeated scans for a
small memory footprint and no background daemon to maintain.

The command is split into `scan`, `summarize`, and `config` so each job has a
predictable output shape. A daemon with a query language would be more powerful,
but it would also make one-off incident response heavier than it needs to be.
