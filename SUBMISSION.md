# Team submission · Will Mira catch her bus?

**Team** Solo  **Members** Arghya Gayen

## How to reproduce the result

- Python 3.14.10 (tested version), standard library only, no setup.
- One command for a folder of input files: `python shuttle.py <DATA_FOLDER> --out output.jsonl`
- The main challenge uses no model and no network. An optional practice-demo line can use Gemini (`gemini-3.1-flash-lite`). It is off by default, sends only route and gate, and falls back to a template.
- Outputs: `output/pilot.jsonl` 1113/1113, 20.00/20. `output/rollout.jsonl` 11125/11125, 20.00/20.
- Changed-folder check: `python make_test.py` (no `checks.jsonl`, shuffled rows, one repeated dispatch row) gave identical answers at both sizes.

## One decision in plain English

Mira (`mira.sen@tamarind.example`) asked at 09:00 on 14 December: "I'm at Gate 4. Where should I go?" (question `x79d029af5305`).

**Walk to Gate 7 for route R017.**

- Identity: staff `U00803`, alias `xf85cdf044208`
- Ticket: mail `x2ca6055f4c19`, trip `tripc14414d4127f`
- Gate: transport sheet `xc415aa839e9f` and marshal confirmation `x0fe2de0de277` agree
- Rejected: marshal record `x320a6fe70390` says Gate 4, but that marshal's access had ended

A repeated confirmation changes nothing. In a simulated update, a new sheet says Gate 5 while the marshal still says Gate 7. The answer becomes "still checking, ask the transport desk". A forgotten note is withheld and its text is not printed.

## Performance

Machine: Intel i5-11260H, 15.73 GB RAM, Windows 11, Python 3.14.10.
Baseline: the same rules without indexes, so each lookup rescans the table.
Peak memory: Windows peak working set of the process.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 10.51 | 34.1 | 18.5 ms | 20.00/20 |
| 1,000 | Entry | 0.20 | 37.1 | 0.114 ms | 20.00/20 |
| 10,000 | Baseline | 1163.35 | 158.2 | 169.3 ms | 20.00/20 |
| 10,000 | Entry | 1.66 | 188.6 | 0.107 ms | 20.00/20 |

Warm p95 (baseline / entry): 16.85 / 0.135 ms at 1,000 and 166.21 / 0.093 ms at 10,000. Baseline used 50 questions x 2 passes; entry used 300 x 5.

**Records read again after a change:** the rider's alias rows, the mail sent to them and the trip's 8 dispatch rows.

**Trade-off:** indexes use more memory (188.6 MiB against 158.2 MiB) for much faster lookups.

**If inputs doubled (expected, not measured):** load time and memory would roughly double, and lookup time should stay about the same.

**Still needs human judgement:** when the sheet and marshal disagree, or a confirmation is missing, the rider must ask the transport desk.
