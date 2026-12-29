# Decision log

| # | Date | Decision | Why | Trade-off |
|---|---|---|---|---|
| 001 | 2026-12-29 | DuckDB, rebuilt from raw files | Rolling windows are analytical queries; the database stays disposable | Weaker concurrent writes than a server database |
| 002 | 2026-12-29 | xG is optional in the schema. Superseded by 009 | football-data.co.uk has it only for 2026/27 in the seasons checked; Understat was down when checked | Features must handle missing xG |
| 003 | 2026-12-29 | Market average closing odds are the benchmark | Pinnacle is missing for 170 of 380 Premier League matches in 2025/26 and has no columns in 2026/27 | The average carries a higher margin: 4.2% in 2024/25, 5.7% in 2025/26 |
| 004 | 2026-12-29 | Market maximum odds are not a benchmark | Its overround falls to 0.83, which suggests stale or wrong prices | None for evaluation |
| 005 | 2026-12-29 | Odds stored in long format | The set of bookmakers changes every season; new ones add rows, not columns | Comparisons need a pivot |
| 006 | 2026-12-29 | `match_id` has no date | Postponed matches change date | Assumes each pair meets once per season at each ground; breaks for some leagues and play-offs |
| 007 | 2026-12-29 | Every build creates a new database and swaps it in | Repeated runs cannot create duplicates; a failed run keeps the old database | All files are parsed every time, which takes seconds at this size |
| 008 | 2026-12-29 | Implausible market averages go to `quarantined_odds` | One wrong bookmaker price distorts the average and the true value is unknown | Only catches errors large enough to break the overround; 2 rows so far |
| 009 | 2026-12-29 | No xG features; rolling shots and shots on target instead. Replaces the Understat plan | No reliable free xG history: FBref removed it, Understat is down, football-data.co.uk has only 2026/27. Shots are present for 13,212 of 13,213 matches | Shots ignore chance quality: the shots on target difference correlates 0.72 with the xG difference (754 matches, 2026/27) |
| 010 | 2026-12-29 | Shot counts are blanked when shots on target exceed all shots | The wrong number cannot be identified; the result itself is still valid | Affects 2 matches, and only catches impossible values |
| 011 | 2026-12-29 | Each odds snapshot is a new compressed file with the raw API response | Snapshots cannot be collected again, so parsing mistakes must stay fixable; separate files never conflict in Git | Many small files, which need a parsing step before analysis |
| 012 | 2026-12-29 | Only matches that have not started, up to 7 days ahead | In-play prices already contain the score; a league without matches costs no credits | No opening prices from earlier than a week before the match |
| 013 | 2026-12-30 | GitHub Actions collects odds and commits them to a private repository | No server to maintain; the commit history shows when each snapshot arrived | Runs can be late or skipped, so gaps are reported; a schedule in a public repository stops after 60 days without activity |

## Mistakes and surprises

Format: what happened, how it was noticed, what prevents it now.

- **2026-12-29: HTTP 200 without data.** Understat answered with a "We will come back soon" page,
  which was saved as `.json`. Noticed by looking at the first bytes of the file. `check_payload`
  now rejects unexpected content before anything is written to `raw`.
- **2026-12-29: broken average odds.** Mallorca - Barcelona (2025/26) had closing odds that sum to
  0.93, because one price for Barcelona was 5.4 while others were near 1.4. Noticed by the
  overround check, which now sets such rows aside.
- **2026-12-29: suspicious kickoff, not fixed.** Marseille - Paris SG (2025/26) is listed at 22:00
  UK time, later than any other Ligue 1 match. Nothing detects this automatically yet.
- **2026-12-29: result without statistics, open question.** Union Berlin - Bochum (2024/25) is 0-2
  with no shot counts, which suggests a result awarded off the pitch. Still to decide whether such
  matches belong in the training data.
- **2026-12-30: a failing step shown as successful.** In the first `collect-odds` run a secret was
  missing and the program was never installed, yet "Report gaps" passed: the default shell only
  checks the last command of a pipe. The workflow now uses a shell with `pipefail`, checks the
  secrets first and skips later steps when nothing was collected.
