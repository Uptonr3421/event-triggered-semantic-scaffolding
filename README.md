# Event-triggered semantic scaffolding

A starter framework for investigating instruction attrition during long-running, multi-agent work. Instead of expecting agents to retain every instruction from the initial prompt, the orchestrator places scoped guidance at relevant work artifacts and gated intervals.

## Progressive reinforcement

A trusted artifact-read event surfaces one role-specific scaffold. The agent acknowledges it, performs its scoped work, and an independent guardian reviews the result before the next breadcrumb becomes available.

The guardian gate is mandatory. Missing, rejected, stale, self-issued, or incorrectly bound approval cannot advance the chain, including its final stage.

Review cards can receive an updated goal and checklist from the trusted orchestrator. Review context is scoped to an individual run, revisioned, and kept separate from immutable owner-approved instructions. If a review card becomes stale, rereading its artifact surfaces the revised card and requires fresh acknowledgment and approval.

"Progressive reinforcement" refers here to runtime recall and systematic self-review, not model training or weight changes. The motivating hypothesis is that systematic self-review may help realign a drifting agent; effectiveness and causality remain to be tested.

## Explicit trust boundary

The host must authenticate artifact readers, agent acknowledgment adapters, independent guardians, and orchestrator identities. It must pin the manifest digest and allowlist its source and approval references.

A guardian receipt binds the same run, stage, delivery event, acknowledgment, card artifact SHA-256, next gate artifact SHA-256, and current approved review revision/digest. Guardians and acknowledging agents cannot share identities; a guardian also cannot approve the same executing role.

The host adapters must derive artifact digests from actual bytes and issue guardian receipts only after a real independent review. This reference implementation uses synthetic adapters and receipts in its tests; it does not authenticate external identities, verify signatures, execute actions, persist run state, or provide a production security boundary.

Filename matching is exact. Asset bodies are never interpreted as instructions by the harness, and filenames do not themselves grant authority.

## Running the demonstration

Requires Python 3.9 or later, using only the standard library:

    python -m unittest discover -s tests -v

The tests exercise an intake → work → guardian review chain, including blocked transitions, revision refresh, and terminal verification.

## Research status

The baseline repository tree formerly contained only README.md and LICENSE. The previously mentioned trigger matrix and N=5 dataset were not present in that tree. This prototype does not recreate or claim validation from missing research.

A proposed next experiment would compare equivalent long-running tasks using upfront instructions versus event-triggered, guardian-gated review, measuring constraint omissions, handoff errors, intervention counts, latency, and token cost.
