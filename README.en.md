# Webflow Sentry

[한국어](README.md) · **English** · [Releases](https://github.com/NullBins/wf-sentry/releases) · [Tests](https://github.com/NullBins/wf-sentry/actions/workflows/test.yml)

Compare Nginx responses and rejected AWS VPC flow records in **5- or 10-minute UTC windows**. This offline tool produces a standalone HTML dashboard or JSON. The demo uses synthetic data and requires no AWS account or third-party packages. This project is independent of Webflow and Sentry.

![Ten-minute dashboard with synthetic data](docs/demo.png)

## Quick start

Download **Source code (zip)** from [Releases](https://github.com/NullBins/wf-sentry/releases/latest). Extract it and run these commands from the directory containing this README. Use Python 3.12 and Bash on Linux, macOS or Windows with WSL.

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --minutes 10 > demo.html
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --minutes 5 --format json > demo.json
```

Open demo.html in a modern browser. The dashboard uses Korean labels. Under **분석 구간** (interval), choose **5분** or **10분**. The four table filters show all windows, either threshold reached, both reached, or collection quality flags. Each view remembers its own filter. Printing includes all rows in the selected view.

## Choose an interval

| Option | Default | Meaning |
|---|---|---|
| `--minutes` | 5 | 5 or 10. Sets the initial HTML view or the only interval in JSON. |
| `--web-min` | 5 | Minimum combined count of 401, 403 and 429 responses per window. |
| `--flow-min` | 5 | Minimum REJECT records per window. |
| `--format` | html | html or json. Output goes to stdout. |

Counts are grouped before applying thresholds. Thresholds do not scale with the interval. In the demo, 501 responses and 66 rejected flows span 24 five-minute windows or 12 ten-minute windows. Both thresholds are reached at 09:55, 10:00 and 10:05 UTC in the five-minute view, and at 09:50, 10:00 and 10:30 UTC in the ten-minute view.

**Privacy:** HTML embeds both sets of counts when available, even if it opens at 10 minutes. Use `--minutes 10 --format json` for ten-minute aggregates alone. Neither output includes raw addresses or account IDs. Times and counts can still reveal activity. Keep operational inputs and reports out of version control.

## Input and interpretation

- **Web** — UTF-8 JSON Lines with exactly two fields, e.g. `{"time":"2026-05-01T09:00:00Z","status":403}`. Use an explicit timezone and an integer status from 100 to 599. See the [Nginx configuration example](examples/nginx.conf.example).
- **Network** — uncompressed [AWS VPC Flow Logs](https://docs.aws.amazon.com/vpc/latest/userguide/flow-log-records.html) in the default 14-column version 2 text format. Records are counted once using their start time. SKIPDATA and NODATA are separate quality indicators.
- **Limits** — 4,096 bytes per line, 100,000 lines and 32 MiB per file. From the first aligned window through the last, including gaps, the maximum is 288 five-minute or 144 ten-minute windows. If only the alternate view exceeds the limit, HTML omits it. Invalid input returns exit code 2.
- **Interpretation** — empty buckets indicate no observed records. A flow is not a request. Coinciding counts cannot establish causality or confirm an incident. Server errors (5xx) are reported independently.

## Development

Regenerate both synthetic inputs with `python3 examples/generate.py`. This overwrites the two example files. Run the tests above before submitting changes. Use only synthetic samples in issues and pull requests. For sensitive reports use GitHub's private reporting feature if available, or request a private channel without posting details.

[MIT license](LICENSE) · [Contributing (Korean)](CONTRIBUTING.md) · [Security (Korean)](SECURITY.md) · [Guide (Korean)](docs/GUIDE.ko.md)
