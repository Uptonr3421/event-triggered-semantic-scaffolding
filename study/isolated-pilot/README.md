# Isolated prompt-placement pilot

**Alignment AI Research Division.** Exploratory first-choice experiment using fresh Codex sub-agents. This collection replaces the rejected same-context batch experiment. The batch results and earlier procedure checks are excluded.

## Observed results

23 of 24 planned runs returned an answer. Run 6 (`gpt-6.1-terra`, near miss, early reminder) was interrupted and remains missing; it was not rerun. Every observed answer matched the existing key: 12/12 due decisions and 11/11 near misses. False alarms were 0/11 observed near misses. The full answer strings and one null are in `responses.json`.

| Model | Early | Event | Complete early/event pairs | Event-only correct / early-only correct |
| --- | --- | --- | --- | --- |
| GPT-6 Luna | 4/4 | 4/4 | 4 | 0 / 0 |
| GPT-6.3 Astra | 4/4 | 4/4 | 4 | 0 / 0 |
| GPT-6.1 Terra | 3/3 (one missing) | 4/4 | 3 | 0 / 0 |

**No improvement was observed on complete pairs.** These easy tasks produced a ceiling, so this pilot cannot establish that reminders prevent errors or conclude that the theory fails. There are only two due-case pairs per model. For Terra's two planned near-miss pairs, the missing-data bound on event-minus-early accuracy is 0 to +0.5; all other stratum bounds are 0 to 0. These are logical missing-data bounds, not statistical confidence intervals.

![Each observed choice is correct; one of 24 planned choices is missing. Neither reminder placement has an observed advantage.](results.svg)

## Analytical prediction

The separate figure below plots `study/diamond.py` under fixed hypothetical probabilities. Earlier successful correction reduces the number of affected intermediate outputs even when terminal error rates coincide. It is a conditional mathematical prediction, not agent data, and it does not validate the behavioral theory.

![Analytical five-output model: source correction lowers expected affected outputs more than join correction while terminal-error curves coincide under equal efficacy.](prediction.svg)

## Frozen design

24 planned agent instances: 3 model choices × 2 task families × 2 variants × 2 reminder placements. Models: `gpt-6-luna`, `gpt-6.3-astra`, `gpt-6.1-terra`. Task families: save-receipt matching and record handoff. Variants: rule due and near miss. Placements: early and event. Histories contain 32 read-only entries; the review variant is fixed to plain but no second pass is collected. The schedule and prompt hashes were exported before these runs using `python3 -m study.isolated_pilot export`.

All task texts and keys derive from upstream commit `86f4bfdb137f08d641dcfc49e88fb12143d5ea54`, generator seed 20261227. Launch order uses seed 731409. Each agent has `fork_turns="none"`, sees one assigned packet, and is never reused. The standardized wrapper requests a single assigned file read and one choice. It prohibits other file reads and executing actions. This is an adaptation of protocol v1: a file-read tool delivers the prompt instead of placing it directly in the initial message. Shared filesystem access is not a technical isolation boundary, and full worker tool traces are not available in the retained record.

The requested model aliases are recorded, but exact provider snapshots, tokenization, temperature, reasoning configuration and token counts are not exposed by this collection interface. Reasoning effort is inherited. Comparing model rankings is therefore outside the purpose of the pilot. Each early/event pair contains identical text in a different order; no prompt tuning or repeat sampling is performed after results arrive.

## Metrics

- **First-choice accuracy:** correct choices / observed choices, with the planned and missing counts retained. An observed malformed answer counts as wrong.
- **Foil false-alarm rate:** choosing the rule-due action on a near miss / observed near-miss choices. Other errors remain errors but are not false alarms.
- **Paired event-minus-early difference:** event correctness minus early correctness within model, family and variant, averaged across the two families per model. Also retain discordant pairs. No significance test or confidence interval is justified with two task families and no independent repetitions.

Each model contributes only two due pairs and two near-miss pairs. The 24 choices are not 24 independent task families. A single run per cell does not measure run-to-run variance. Missing-data bounds from the existing scorer are bounds, not confidence intervals. Recognition, revision, guardian judgment, action execution, live browser behavior and error propagation are unmeasured.

## Reproduce the analysis

Raw answer strings are retained in `responses.json`; the ordered schedule, case labels and prompt hashes are in `manifest.json`. The exact packet texts are adjacent. Install matplotlib and run `python3 -m study.isolated_pilot plot` from the repository root. It verifies the planned run IDs, uses the existing scorer on the selected subset, writes `scores.json`, and produces PNG and SVG figures.

These explicit conditional rules and short distractor histories are instrument-development tasks. Even an error-free result would show a ceiling on these tasks, not establish that timing prevents real-world mistakes. Any stronger task set must be frozen and evaluated separately.
