# Event-triggered semantic scaffolding

**Can a reminder prevent a mistake before it spreads across a team of agents?** A reviewer might catch the mistake at the end. Both workflows could deliver the same answer, even if one team spent most of the run working from a bad assumption.

This repository pairs a Python reference implementation with a research note, an exact propagation model and a controlled experiment. The motivating case is a browser agent that has attempted a save and has no matching receipt. Should it try again, check the record, or report success?

| Start here | What you can inspect |
| --- | --- |
| [Research note](docs/research.md) | Failure-State Debt, a prediction about review placement, a counterexample and prior work |
| [Mechanism](docs/mechanism.md) | Trigger matrix, evidence rules, replay, revision and host responsibilities |
| [Study protocol](docs/protocol.md) | Matched reminders, independent recognition probes, scoring and falsification |
| [Scripted handoff](examples/handoff.py) | A worker claims success, an independent check rejects the plan and a corrected proposal advances |

## Results and visualizations

![Alignment AI Research Division: every observed pilot choice was correct, with one of 24 planned runs missing. No timing advantage was observed.](study/isolated-pilot/results.svg)

The isolated pilot recorded **23 correct responses from 24 planned runs**, with one interruption. It found no observed advantage for event reminders on these easy synthetic tasks. This does not establish the theory or rule out a benefit on harder tasks.

[View the metrics, exact prompts and limitations](study/isolated-pilot/README.md) · [Analytical prediction](study/isolated-pilot/prediction.svg) · [PNG download](study/isolated-pilot/results.png)

## Run locally

Python 3.9+ and the standard library suffice for the Python examples. Run from the repository root. Install the reference module with `python3 -m pip install .`; plotting additionally requires matplotlib. Figures can be regenerated with `python3 -m study.isolated_pilot plot` and `python3 -m study.plot_prediction`.

```sh
python3 -m unittest discover -s tests -v
python3 -m examples.handoff
python3 -m study.diamond
python3 -m study.probes plan > prompts.jsonl
```

The handoff prints one trace row per recorded event. The calculation prints exact fractions for hypothetical inputs. The plan exports 128 decision packets and makes no API calls. The optional Wolfram Language calculations are in [diamond.wl](study/diamond.wl) and [bypass.wl](study/bypass.wl).

## How the mechanism works

A trusted host observes a relevant state while reading a work artifact. A pinned manifest selects a role-specific card. In schema 2, the worker acknowledges the card and records evidence for every check against a particular proposed output. A separate guardian assesses that output. Only a valid approval can advance the chain, including the final gate. Revised review cards require fresh acknowledgment and review. Schema 1 remains available for existing integrations.

Here *progressive reinforcement* means bringing the relevant instruction back into the task at a decision point. No model weights change. Acknowledgment, correct action and independent verification are separate observations.

**Trust boundary.** The harness checks bindings and order. The host must authenticate participants, pin approvals, derive signals and digests from real observations, verify evidence and mediate actions. The examples use synthetic identities and scripted judgments. There is no browser control, signature verification, durable run storage or production authorization service.

## Research status

The mathematical predictions are conditional on stated assumptions. The examples test software behavior. No effect on live agents has been established. The [initial description](https://github.com/Uptonr3421/event-triggered-semantic-scaffolding/commit/f8c56803bb99fa36616c5d0f627b2edfd58f1dcb) mentioned a trigger CSV and an N=5 elicitation dataset. Neither was in the initial tree or the [starter tree](https://github.com/Uptonr3421/event-triggered-semantic-scaffolding/tree/65bd00780e6461150e004bc85d73459b03ce5b8c). The examples and study cases here are newly authored synthetic material.

[Apache License 2.0](LICENSE)
