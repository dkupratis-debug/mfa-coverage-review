# MFA Coverage Review

[![Offline regression tests](https://github.com/dkupratis-debug/mfa-coverage-review/actions/workflows/test.yml/badge.svg)](https://github.com/dkupratis-debug/mfa-coverage-review/actions/workflows/test.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**How many enabled accounts have evidence of both enrollment and enforcement?** A registration report alone cannot answer that. This Python CLI separates confirmed coverage, missing evidence, policy gaps and dated exceptions. It reads one offline CSV and never connects to a directory.

[Try the fictional sample](examples/review.csv) · [Review the decision logic](review.py) · [See regression cases](test_review.py) · [Data handling](SECURITY.md)

## Demo

![Terminal recording of python3 review.py examples/review.csv --as-of 2026-12-13 on the fictional sample, printing Covered 2/6 (33.33%) with gap, expired, exception and unknown findings, then exit code 1](assets/demo.gif)

Recorded run of `python3 review.py examples/review.csv --as-of 2026-12-13` against the included fictional sample. The CLI reports 2 of 6 enabled accounts covered (33.33%), lists the gap, expired, exception and unknown findings, and exits with code 1 because review is required.

## Run the example

Use Python 3.10 or newer. No packages, account or network connection are needed. From a terminal in this repository, run the following commands.

```powershell
python review.py examples/review.csv --as-of 2026-12-13
python review.py examples/review.csv --as-of 2026-12-13 --json
python -m unittest discover -v
```

The example deliberately exits with code **1**. It contains seven fictional records, including one disabled account. Only two of the six enabled accounts have both controls confirmed.

```text
MFA review on 2026-12-13 UTC
Covered 2/6 (33.33%)
Disabled and excluded 1
Admins without confirmed coverage 1
Gap (1) at CSV records 3
Expired (1) at CSV records 5
Exception (1) at CSV records 6
Unknown (1) at CSV records 4
Check enforcement (1)
Check enrollment (1)
Review exception (1)
Verify evidence (1)
```

**Try a boundary case.** Run the sample with `--as-of 2026-12-14`. The exception at record 6 moves to expired. The 33.33% stays unchanged because an exception does not demonstrate coverage. Record numbers start at 2 after the header.

## Input and decision rules

Use the exact UTF-8 CSV header below. The file limit is 1 MiB and 10,000 data records. Keep real inventories out of Git and never use emails as identifiers.

```csv
ref,role,enabled,enrolled,enforced,exception_until
A-0001,admin,yes,yes,yes,
```

| Field | Meaning |
| --- | --- |
| ref | Unique local alias, A- followed by four ASCII digits |
| role | admin or member |
| enabled | yes or no |
| enrolled | yes, no or unknown for registration evidence |
| enforced | yes, no or unknown for an applicable MFA requirement |
| exception_until | Empty or the last valid date of a documented exception, YYYY-MM-DD |

Every row is validated before a report is emitted. Disabled accounts are excluded. Among enabled accounts, two yes values count as covered. Any unknown takes precedence over an exception. Other records are gaps, exceptions or expired exceptions based on the review date, which defaults to today in UTC. Each open item gets one first action. Check enrollment before enforcement if both are absent. The admin count overlaps these categories.

| Exit | Meaning |
| --- | --- |
| 0 | At least one enabled account and every enabled account covered |
| 1 | Review required, including valid exceptions or no enabled accounts |
| 2 | Invalid input or arguments. No partial report |

## What this can establish

The report measures the supplied inventory. It cannot establish that a challenge happened on a particular login, validate an exception approval, rate authenticator strength or certify compliance. See [NIST SP 800-63B](https://pages.nist.gov/800-63-4/sp800-63b.html) for the broader authentication context. The classifications above are demonstration rules.

No aliases, raw records or paths appear in the report. Record positions and totals can still be sensitive. See [SECURITY.md](SECURITY.md) before adapting the demo. Licensed under [MIT](LICENSE).
