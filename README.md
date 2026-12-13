# bitemporal-decision-engine

Which gate should this rider walk to, based only on what was known at the time they asked?

A Python (standard library only) solution to a hackathon challenge about a company shuttle. It matches a login to one employee, finds their current ticket, shows a gate only when two independent records agree, and keeps forgotten notes out of answers. All data in the challenge is fictional.

## What it does

- Resolves email addresses that change owners over time.
- Gives a gate only if the approved transport sheet and the confirmed marshal record agree. Otherwise it says to ask the transport desk.
- Ignores future, draft and access-ended records.
- Explains which records were used and which were rejected (`--why`).

## Run

Tested on Python 3.14.10. The data is in `data/`, saved results are in `output/`, and `check.py` scores them.

```sh
python shuttle.py <DATA_FOLDER> --out output.jsonl
python check.py shuttle 1000 output/pilot.jsonl
python shuttle.py <DATA_FOLDER> --demo
python shuttle.py <DATA_FOLDER> --why <QUESTION_ID>
```

`<DATA_FOLDER>` holds `aliases`, `dispatch`, `mail`, `notes`, `questions` and `staff` as `.jsonl` files.

## Results

Measured on an Intel i5-11260H, 15.73 GB RAM, Windows 11. The baseline applies the same rules without indexes.

| Company size | Approach | Total seconds | Peak memory (MiB) | Checker |
| ---: | --- | ---: | ---: | ---: |
| 1,000 | Baseline | 10.51 | 34.1 | 20.00/20 |
| 1,000 | Indexed | 0.20 | 37.1 | 20.00/20 |
| 10,000 | Baseline | 1163.35 | 158.2 | 20.00/20 |
| 10,000 | Indexed | 1.66 | 188.6 | 20.00/20 |

## Practice tracks

`python run_all.py` runs four smaller exercises: recipient disambiguation, memory with deletion, evidence packing and job scheduling. It needs the practice data in `practice/`.

## Optional model use

Off by default. When enabled, `llm.py` sends only the route and gate to Gemini to reword one brief, and falls back to a template if validation fails.
