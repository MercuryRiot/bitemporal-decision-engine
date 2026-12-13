# bitemporal-decision-engine

Which gate should this rider walk to, based only on what was known at the time they asked?

A Python (standard library only) solution to a hackathon challenge about a company shuttle. All data in the challenge is fictional.

## The problem

The bus for route R017 moves from Gate 4 to Gate 7, but the rider's email still says Gate 4. Several employees share her name, email addresses change owners, and she has asked for a note to be forgotten.

## How an answer is built

Each question gives a time and the person asking. The answer has four parts:

1. **Identity:** match the login to exactly one active employee at that time.
2. **Passage:** find their latest valid ticket, resolving the recipient address at the time it was sent.
3. **Decision:** give a gate only if the approved transport sheet and the confirmed marshal record agree. Otherwise, ask the transport desk.
4. **Note:** include the latest personal note only if it has started and has not been forgotten.

```mermaid
flowchart TD
    A[Question + time] --> B{Exactly one employee?}
    B -- no --> N[All four parts null]
    B -- yes --> C{Valid trip ticket?}
    C -- no --> X[No decision or note]
    C -- yes --> D{Sheet and marshal agree?}
    D -- yes --> G[Show gate]
    D -- no --> T[Ask transport desk]
    G --> E[Add eligible note]
    T --> E
```

Future, draft and access-ended records are ignored.

## Example: Mira's morning (10,000-person data)

| Time         | Gate | Why                                     |
| ------------ | ---- | --------------------------------------- |
| 08:43        | 4    | Sheet and marshal agree                 |
| 08:52        | none | New sheet, no matching confirmation yet |
| 08:53 onward | 7    | Sheet and marshal agree again           |

## Run

Tested on Python 3.14.10. No packages to install.

```sh
python shuttle.py data/10000/shuttle --out output/rollout.jsonl
python check.py shuttle 10000 output/rollout.jsonl
python shuttle.py data/10000/shuttle --demo
python shuttle.py data/10000/shuttle --why x79d029af5305
```

| Flag         | Purpose                                                      |
| ------------ | ------------------------------------------------------------ |
| `--out`      | Write answers as JSON Lines                                  |
| `--demo`     | Timeline, rejected records, repeated message and live update |
| `--why`      | Records used and rejected for one question                   |
| `--stats`    | Run time and peak memory                                     |
| `--baseline` | Same rules without indexes                                   |

## Results

Intel i5-11260H, 15.73 GB RAM, Windows 11.

| Company size | Approach | Total seconds | Peak memory (MiB) |  Checker |
| -----------: | -------- | ------------: | ----------------: | -------: |
|        1,000 | Baseline |         10.51 |              34.1 | 20.00/20 |
|        1,000 | Indexed  |          0.20 |              37.1 | 20.00/20 |
|       10,000 | Baseline |       1163.35 |             158.2 | 20.00/20 |
|       10,000 | Indexed  |          1.66 |             188.6 | 20.00/20 |

```mermaid
xychart-beta
    title "Total seconds: baseline 1163.35, indexed 1.66"
    x-axis [Baseline, Indexed]
    y-axis "Seconds" 0 --> 1200
    bar [1163.35, 1.66]
```

[Interactive results dashboard](https://mercuryriot.github.io/bitemporal-decision-engine/)

Indexes use more memory in exchange for much faster lookups.

## Architecture

```mermaid
flowchart TD
    rider((Rider)) -->|asks| cli[Shuttle CLI]
    questions[Questions] -->|loads| cli
    subgraph shuttle [shuttle.py]
        cli -->|loads records| store[(Indexed record store)]
        cli -->|runs| answer[Answer workflow]
        answer -->|reads records| store
        answer -->|resolves first| identity[Identity match]
        answer -->|checks ticket| passage[Ticket validation]
        answer -->|checks gates| decision[Gate decision]
        answer -->|checks note| notes[Note eligibility]
        answer -->|produces| out[Answer JSONL]
    end
    subgraph practice [Practice tracks]
        people[People matching]
        memory[Memory retrieval]
        context[Context packing]
        rush[Rush scheduling]
    end
    rush -->|requests wording| brief[llm.py]
    brief -.->|rewrites brief| gemini{{Gemini API}}
```

[![Architecture diagram](https://gitdiagram.com/diagram-badge.svg)](https://gitdiagram.com/mercuryriot/bitemporal-decision-engine)

## Practice tracks

`python run_all.py` runs four smaller exercises.

| Track   | File               | Task                                                      |
| ------- | ------------------ | --------------------------------------------------------- |
| People  | `track_people.py`  | Pick the right recipient among shared names, or ask       |
| Memory  | `track_memory.py`  | Answer about past plans without restoring deleted notes   |
| Context | `track_context.py` | Decide print or hold within a size budget                 |
| Rush    | `track_rush.py`    | Schedule briefs on 24 workers, with retries and deadlines |

## Testing

- `python regress.py --full` runs the regression layers (L0 to L11).
- `python make_test.py` copies the data without answer fingerprints, shuffles rows, repeats one dispatch record and checks that answers do not change.

## Project layout

| Path                                    | Contents                   |
| --------------------------------------- | -------------------------- |
| `shuttle.py`, `demo.py`                 | Main solution and demo     |
| `practice.py`, `track_*.py`, `bench.py` | Practice tracks and timing |
| `llm.py`                                | Optional model wording     |
| `data/`, `practice/`, `output/`         | Inputs and saved results   |
| `SUBMISSION.md`                         | Submission note            |

## Optional model use

The main solution uses no model. When enabled for the practice demo, `llm.py` sends only the route and gate to Gemini to reword one brief, and falls back to a template if validation fails.

## License

The MIT license covers the solution code written for this project. It does not cover the challenge data, `check.py` or the practice materials, which belong to the challenge organisers.
