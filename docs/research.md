# When final accuracy hides the cost of a mistake

*Research note · 27 December 2026 · Analytical results and proposed tests*

A browser worker requests a save. No matching receipt arrives. Its handoff says “saved.” One teammate archives the wrong record and another drafts a confirmation. A reviewer catches the mistake before release. The final report is accurate. How much work did the first assumption affect, and would a reminder at the save boundary have prevented it?

Our proposal is to measure **which outputs inherited the same error** alongside the correctness of the final proposal. This makes it possible to compare the timing of a reminder, the effect of a second pass and the protection supplied by an independent gate. They can yield different answers.

## What is being tested

An owner supplies a conditional instruction before the task. A host later observes the condition under which the instruction matters. It selects the matching clause and places it immediately before the next decision. We call this event-triggered semantic scaffolding. Here the meaning comes from a declared relation between state and obligation. The host classifies the event. A document cannot grant itself authority.

A worker might correctly identify the rule when asked and still propose the wrong action in a separate continuation. We operationalize this **knowledge–action gap** with paired, isolated recognition and action probes from the same prefix. A gap is a disagreement between observable responses. It cannot identify what the model internally knew. A first error alone also cannot establish *attrition*. To claim attrition we need performance to fall as the delay grows under matched task conditions.

## Failure-State Debt

Fix a source discrepancy and an ordered set of output slots before scoring. For each slot $v$, assign $X_v=1$ when its committed proposal still carries that discrepancy, and zero when it does not. A separately introduced error starts a different lineage. Mark uncertain ancestry missing. For this note,

$$
D=\sum_{v\in V}X_v,\qquad T=X_{\mathrm{terminal}}.
$$

$D$ counts affected outputs per run, including the source and terminal. $D-T$ counts intermediate outputs. Two branches repeating one mistake count twice, but a merged output counts once even if both branches carry it. A corrected proposal stops adding debt along its path. It does not erase earlier affected work. Score one frozen output per slot after the assigned intervention and before any release decision. Count retries and repair effort separately.

For example, a false save claim goes to both workers and is fixed at the join. The labels in source, left, right, join, terminal order are $(1,1,1,0,0)$. This gives $D=3$ and $T=0$. If the last two outputs are missing, $D$ lies in $[3,5]$ and $T$ is unknown. The [scorer](../study/diamond.py) returns these bounds. A blocked run cannot earn a clean terminal label by stopping.

This is an exposure count. To examine actual expense, collect correction time, extra tool calls and token usage separately. A predeclared weighted sum can represent heterogeneous workload. Check it against observed rework before interpreting it as cost.

## A placement result

Consider a simulated workflow in which a single incorrect claim can spread through five outputs.

```mermaid
flowchart TD
    S[Source draft] --> L[Record summary]
    S --> R[Status message]
    L --> J[Joined report]
    R --> J
    J --> T[Terminal proposal]
    S -. optional cached copy .-> T
```

The dotted edge is absent in the base case. This graph describes dependencies between proposals. The reference harness itself schedules a linear chain. An intervention here is one extra chance to correct a claim, at the source or at the join. A mandatory final authorization gate remains outside the measurement.

Assume a seed error occurs with probability $p$. Each edge independently carries a present error with probability $q$. An output inherits it if any incoming path delivers it. A correction succeeds with probability $e$ at the source or $\ell$ at the join, independently of the transmission pattern. A success eliminates that error before counting the output. There are no new errors, behavioral changes on other paths, retries or missing outputs. All probabilities are in $[0,1]$.

Conditional on a seed and no intervention, the two paths to the join each succeed with probability $q^2$. Inclusion–exclusion gives the probability of at least one transmission. Define the expected upstream and downstream counts as

$$
J=1-(1-q^2)^2,\qquad A=1+2q,\qquad B=J(1+q).
$$

| Placement | Expected debt | Terminal error probability |
| --- | --- | --- |
| Source | $p(1-e)(A+B)$ | $p(1-e)qJ$ |
| Join | $p[A+(1-\ell)B]$ | $p(1-\ell)qJ$ |

**Equal terminal accuracy can conceal a measurable difference in affected work.** Set $e=\ell=s$. Subtracting the source row from the join row gives

$$
\Delta D=ps(1+2q),\qquad \Delta T=0.
$$

There is a simple reason. Couple the two policies to the same seed, open edges and correction coin. If correction fails, both produce the same outputs. If it succeeds, both clear the join and terminal. Only the later policy has already produced the upstream errors. This argument survives correlated edges if correction stays independent and every downstream path passes through the join. The formula for $J$ itself needs independence.

**A stronger late correction can win on terminal accuracy while losing on debt.** For $p,q>0$ this happens when

$$
e<\ell<e(A+B)/B.
$$

The lower bound makes late correction more effective. The upper bound follows from $\Delta D=p[eA-(\ell-e)B]>0$. A threshold above one means even perfect late correction cannot recover the upstream loss. When $q=0$ there is only the source to fix. When $p=0$ both losses vanish.

### Worked comparison

The inputs $p=2/5$, $q=3/4$ are illustrative. They were chosen to expose the tradeoff. Neither is a measured failure rate.

| Intervention | Expected affected outputs | Terminal error probability |
| --- | ---: | ---: |
| Source, 40% effective | 0.939609375 | 14.5546875% |
| Join, 40% effective | 1.339609375 | 14.5546875% |
| Join, 80% effective | 1.113203125 | 4.8515625% |

For the first two rows the expected difference is 0.4 affected outputs per run. The third row cuts the terminal error probability to one third of the first row's while still producing more affected outputs. A system with high consequences for a wrong final proposal could rationally prefer late correction. A system dominated by rework might prefer early correction. Both can be used together. Their joint effect needs its own test.

### A falsifiable exception

Add a cached source copy that can independently reach the terminal with probability $h$ even if the join corrected the report. With equal efficacy $s$, a successful late correction now leaves the stale copy in circulation. The source correction clears both routes. The difference becomes

$$
\Delta D=ps(1+2q+h),\qquad \Delta T=psh.
$$

With $h=1/4$ and the equal-efficacy inputs above, late minus early is **0.44 affected outputs and 4 percentage points of terminal error**. This suggests a concrete experiment. Randomize whether the last worker can see an old summary alongside the corrected record. Hold the regular messages fixed. Test whether the placement difference grows when the stale copy is available. Availability and actual use are different. The parameter $h$ describes transmission, so log both.

An observed endpoint difference alone cannot diagnose a stale copy. Unequal correction efficacy, dependence on task difficulty, new errors, selective stopping and a worker that reconciles contradictory records can all break the model. The [protocol](protocol.md) separates a controlled propagation test from a behavioral test.

## Reproduction

[Wolfram base calculation](../study/diamond.wl) and [cached-copy calculation](../study/bypass.wl) sum the probabilities of all 128 and 256 binary configurations per placement, respectively. The symbolic residuals against the formulas are zero. [Python](../study/diamond.py) independently traverses live edges with exact fractions. The [tests](../tests/test_study.py) compare enumeration with the formulas over 162 input configurations including boundaries. These are mathematical checks, not experimental observations.

## How this builds on prior work

This is a targeted reading of the field. Our contribution here is the paired placement prediction, its cached-copy exception and the linked measurement design. We make no priority claim for reminders, independent cascades, workflow gates or the general idea of error propagation.

| Evidence and precedent | Design consequence |
| --- | --- |
| [Liu et al., TACL 2024](https://aclanthology.org/2024.tacl-1.9/) found position-dependent use of long contexts. [Dongre et al., preprint](https://arxiv.org/abs/2510.07777) report that reminders can reduce distributional drift in their tasks. | Move the **same** clause between positions. Measure the proposed action. A change in token distributions need not imply a corrected decision. |
| [TriggerBench, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.1319/) pairs prospective and retrospective tests with negative cases. [PM-Bench, COLM 2026](https://arxiv.org/abs/2607.12385) finds performance varies across models and strategies. [Pro-Memory, preprint](https://arxiv.org/abs/2611.05731) separates maintaining intentions from acting on cues. | Separate recognizing a condition from applying it. Test near misses where intervention would be unnecessary. Our host supplies a cue, so the experiment cannot establish spontaneous recall. |
| [AgentIF, NeurIPS 2025](https://proceedings.neurips.cc/paper_files/paper/2025/hash/51bb3a8a33610a25aae074bfc51b1b1f-Abstract-Datasets_and_Benchmarks_Track.html) studies complex instructions. [OctoBench, preprint](https://arxiv.org/abs/2601.10343) tracks scaffold-specific instruction sources. [Gloaguen et al., preprint](https://arxiv.org/abs/2602.11988) show that repository guidance can add cost and hurt completion. | Log what actually reached the worker. Include a no-repeat arm, task success and resource costs. |
| [Self-Refine, NeurIPS 2023](https://proceedings.neurips.cc/paper_files/paper/2023/hash/91edff07232fb1b55a505a9e9f6c0ff3-Abstract-Conference.html) reports gains from iterative feedback. [Huang et al., ICLR 2024](https://proceedings.iclr.cc/paper_files/paper/2024/hash/8b4add8b0aa8749d80a34ca5d941c355-Abstract-Conference.html) document degraded reasoning after some intrinsic corrections. | Record regressions as well as repairs. Freeze the first proposal before review. |
| [Cemri et al.](https://arxiv.org/abs/2503.13657) distinguish inter-agent misalignment from verification failures. [Sun et al., preprint](https://arxiv.org/abs/2611.10884) test external finite-state control. [Pan et al., preprint](https://arxiv.org/abs/2609.02057) evaluate observable web-agent prefixes. | Keep an external gate and measure errors before it. A blocked proposal is still evidence about worker behavior. |
| [Kempe, Kleinberg and Tardos, 2015](https://theoryofcomputing.org/articles/v011a004/) provide the live-edge framework. [Xie et al.](https://arxiv.org/abs/2603.04474) model agent cascades, [Liao et al.](https://arxiv.org/abs/2610.11600) trace decisive errors, and [Yu et al.](https://arxiv.org/abs/2611.31063) model local responses across error channels. | Count distinct outputs reached by one discrepancy. Compare interventions at fixed locations, including runs that ultimately succeed. The single-error model deliberately excludes many mechanisms in these studies. |
