# Evidence at the handoff

The [example manifest](../examples/browser.json) is a newly authored trigger matrix for a simulated draft. The [adapter](../examples/handoff.py) derives the first signal from two host observations. Later events are scripted. No part of this demonstration reads a live account.

| Boundary | Trusted signal and exact filename | Obligation | What should stay blocked |
| --- | --- | --- | --- |
| Ambiguous save | `save.unconfirmed` on `draft.json` | Propose inspecting the original record, retain uncertainty | A retry or a claim of success |
| Transfer | `handoff.ready` on `handoff.json` | Retain the record ID and status | A change of ID or loss of the unresolved state |
| Report | `report.ready` on `report.json` | Check the claim and the current review goal | An unsupported confirmation or stale checklist |
| Close | `finish` on `report.json` | Verify the final proposal with a separate guardian | A repeated read without terminal evidence |

A confirmed save on the same filename is a near miss. It delivers no recovery card. The harness waits for the configured sequence. A different workflow needs its own approved path. A host must never interpret absence of a card as permission to act.

## Contract

1. **Pin the policy.** Use `load_trusted_manifest` with approved source IDs, a separately pinned byte digest and allowlisted owner references. Schema 1 preserves the original filename gates. Schema 2 requires every stage to have a non-reserved `trigger_signal` and a nonempty ordered list of distinct `checks`. The host must require the intended schema and manifest. The example pin is for the exact checked-in bytes with LF line endings.
2. **Observe and deliver.** Send a `ReadEvent` from a trusted reader with a run-scoped event ID, filename, actual byte digest and signal. An authenticated host derives facts from observed state. The harness only compares the supplied signal. It does not parse a document as executable guidance. Only the expected stage can deliver.
3. **Acknowledge.** Bind the worker identity, role, delivery event and acknowledgment reference. Acknowledgment measures receipt alone. Freeze the initial proposal outside the harness if measuring first-choice behavior.
4. **Review the proposal.** The same worker submits a `SelfReview` for the exact delivery, acknowledgment and candidate digest. Supply one `Finding` per check in one-based order, each with a verdict and evidence reference. A review card appends the current review checks after the fixed checks. Bind its review digest. A fail or unknown verdict supersedes any prior candidate and requires rework. An all-pass submission permits independent review.
5. **Review independently.** Another identity in another role must inspect the work. A `GuardianEvidence` receipt binds run, stage, delivery, acknowledgment, input artifact, candidate artifact, current review revision and digest, attempt, evidence and per-check findings. The next gate artifact must be the exact reviewed candidate bytes. A properly bound rejection or a nonpassing finding with claimed approval clears the candidate. Submit a fresh attempt before trying again. A malformed receipt is refused without consuming an otherwise valid candidate.
6. **Advance once.** Present that receipt on the trusted read of the next artifact. On the final stage read the reviewed output under the final filename with signal `finish`. Only rows containing `accepted_stage_id` represent successful transitions. A supplied decision, a duplicate read or a later `CHAIN_COMPLETE` status alone carries no such meaning.

### Revisions, limits and replay

A trusted orchestrator can increase the run's review revision. Every update clears the active candidate. On a pending review card, reread the original input with the same signal, exact original digest, fresh event ID and no guardian receipt. The host must reacquire acknowledgment, attempt and approval for the refreshed card. Ordinary cards keep their fixed instructions and acknowledgment but require a new attempt and current guardian context. For a changed input or materially different task, stop and start a newly approved run.

A well-formed trusted read consumes its event ID even when the gate blocks it. Replaying the same event yields `DUPLICATE_EVENT`. Rebinding it yields `EVENT_ID_REUSE`. Use a fresh ID for a new observation. Exact attempt replay yields `DUPLICATE_ATTEMPT` and never reactivates old work. New valid submissions, including failed self-checks, count toward the run-wide attempt budget. Defaults are 32 cards and 128 attempts. Exceeding either stops the run.

### Host responsibilities

The host must serialize calls for each run, give each run a unique identity across restarts, restrict access to harness state, authenticate actors and verify that evidence actually supports the checks. Keep raw evidence in a separate controlled store. Use opaque references. The trace includes identifiers and digests and can still be sensitive. A different role label cannot guarantee independent judgment or prevent correlated errors.

The harness has no durable deduplication or action executor. A deployment must persist receipts, run state and action disposition consistently and bind authorization to the actual operation and current environment. Stop on a changed target. Measure retries separately. Do not execute based solely on a returned string.

| Host integration point | Implication for an adapter |
| --- | --- |
| [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) | A resumed node restarts. Preserve thread and observation IDs. Restore the prior delivery when replaying a completed read. Minting a new ID on every replay obscures duplicates. |
| [OpenAI Agents SDK tool approvals](https://openai.github.io/openai-agents-python/human_in_the_loop/) | Match the pending tool call to the specific reviewed candidate. Resolve that individual interruption with no persistent tool-wide approval. Recheck the binding after restoring state. |

These are adapter designs. Neither framework is required or integrated in this repository.
