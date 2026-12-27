"""Reference event-driven guidance harness. Adapters are host-authenticated."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping, Optional


class ManifestError(ValueError):
    pass


def safe_id(x):
    return isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", x) is not None


def safe_name(x):
    return isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", x) is not None


def digest_ok(x):
    return isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) is not None


@dataclass(frozen=True)
class Stage:
    id: str
    trigger_filename: str
    agent_role: str
    instruction: str
    next_stage_id: Optional[str]
    owner_approval_ref: str
    provenance: str
    review_card: bool = False
    trigger_signal: Optional[str] = None
    checks: tuple[str, ...] = ()


@dataclass(frozen=True)
class TrustedManifest:
    id: str
    source_id: str
    sha256: str
    start: str
    stages: Mapping[str, Stage]


@dataclass(frozen=True)
class ReviewContext:
    revision: int
    goal: str
    checks: tuple[str, ...]
    approval_ref: str
    provenance: str


@dataclass(frozen=True)
class Finding:
    """One-based position in Delivery.checks, including any revision-specific checks."""
    number: int
    verdict: str
    evidence_ref: str


@dataclass(frozen=True)
class SelfReview:
    run_id: str
    stage_id: str
    delivery_event_id: str
    ack_ref: str
    attempt_ref: str
    work_sha256: str
    findings: tuple[Finding, ...]
    review_context_sha256: Optional[str] = None


@dataclass(frozen=True)
class GuardianEvidence:
    run_id: str
    stage_id: str
    delivery_event_id: str
    ack_ref: str
    guardian_id: str
    decision: str
    card_artifact_sha256: str
    gate_artifact_sha256: str
    review_revision: int
    review_context_sha256: Optional[str]
    evidence_ref: str
    attempt_ref: Optional[str] = None
    findings: tuple[Finding, ...] = ()


@dataclass(frozen=True)
class ReadEvent:
    event_id: str
    source_id: str
    filename: str
    artifact_sha256: str
    guardian: Optional[GuardianEvidence] = None
    signal: Optional[str] = None


@dataclass(frozen=True)
class Delivery:
    status: str
    run_id: str
    event_id: str
    stage_id: Optional[str] = None
    role: Optional[str] = None
    instruction: Optional[str] = None
    owner_approval_ref: Optional[str] = None
    provenance: Optional[str] = None
    manifest_sha256: Optional[str] = None
    artifact_sha256: Optional[str] = None
    review_context: Optional[ReviewContext] = None
    review_context_sha256: Optional[str] = None
    checks: tuple[str, ...] = ()


@dataclass
class Run:
    next_stage: Optional[str]
    pending: Optional[Delivery] = None
    ack_ref: Optional[str] = None
    ack_source: Optional[str] = None
    review: Optional[ReviewContext] = None
    review_sha: Optional[str] = None
    complete: bool = False
    stopped: bool = False
    cards: int = 0
    seen: dict = field(default_factory=dict)
    trace: list = field(default_factory=list)
    candidate: Optional[SelfReview] = None
    attempts: dict = field(default_factory=dict)


def _valid_findings(findings, checks):
    return (isinstance(findings, tuple) and len(findings) == len(checks)
            and all(isinstance(f, Finding) and type(f.number) is int
                    and f.number == i and f.verdict in ("pass", "fail", "unknown")
                    and safe_id(f.evidence_ref) for i, f in enumerate(findings, 1)))


def _summary(findings):
    return tuple((f.number, f.verdict, f.evidence_ref) for f in findings)


def load_trusted_manifest(
    raw: bytes, *, source_id: str, allowed_source_ids: set,
    pinned_sha256: str, approved_owner_refs: set,
) -> TrustedManifest:
    if not safe_id(source_id) or source_id not in allowed_source_ids or not isinstance(raw, bytes):
        raise ManifestError("manifest source or bytes invalid")
    sha = hashlib.sha256(raw).hexdigest()
    if sha != pinned_sha256:
        raise ManifestError("manifest digest mismatch")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError) as e:
        raise ManifestError("invalid manifest JSON") from e
    version = doc.get("schema_version") if isinstance(doc, dict) else None
    if type(version) is not int or version not in (1, 2):
        raise ManifestError("unsupported manifest schema")
    mid, start, rows = doc.get("manifest_id"), doc.get("start_stage_id"), doc.get("stages")
    if not safe_id(mid) or not safe_id(start) or not isinstance(rows, list) or not rows:
        raise ManifestError("invalid manifest identity or stages")

    stages, triggers = {}, set()
    req = {"id", "trigger_filename", "agent_role", "instruction", "next_stage_id",
           "owner_approval_ref", "provenance"}
    for r in rows:
        if not isinstance(r, dict) or not req.issubset(r):
            raise ManifestError("missing stage fields")
        sid, fn, role = r["id"], r["trigger_filename"], r["agent_role"]
        approval = r["owner_approval_ref"]
        prov, ins, nxt = r["provenance"], r["instruction"], r["next_stage_id"]
        review = r.get("review_card", False)
        if (not safe_id(sid) or sid in stages or not safe_name(fn) or
                fn in triggers or not safe_id(role)):
            raise ManifestError("invalid or duplicate stage ID/filename/role")
        if not safe_id(approval) or approval not in approved_owner_refs:
            raise ManifestError("owner approval not allowlisted")
        if not all(isinstance(x, str) and x.strip() for x in (prov, ins)):
            raise ManifestError("missing provenance or instruction")
        if (nxt is not None and not safe_id(nxt)) or not isinstance(review, bool):
            raise ManifestError("invalid next stage or review marker")
        signal, checks = r.get("trigger_signal"), r.get("checks", [])
        if version == 1 and ("trigger_signal" in r or "checks" in r):
            raise ManifestError("signals and checks require schema 2")
        if version == 2 and (
            not safe_id(signal) or signal == "finish" or not isinstance(checks, list)
            or not checks or not all(isinstance(c, str) and c.strip() for c in checks)
            or len(set(checks)) != len(checks)
        ):
            raise ManifestError("schema 2 requires a non-reserved signal and distinct checks")
        stages[sid] = Stage(sid, fn, role, ins, nxt, approval, prov, review, signal, tuple(checks))
        triggers.add(fn)
    seen, node = set(), start
    while node is not None:
        if node not in stages or node in seen:
            raise ManifestError("unknown stage or cycle")
        seen.add(node)
        node = stages[node].next_stage_id
    if seen != set(stages):
        raise ManifestError("unreachable stages")
    return TrustedManifest(mid, source_id, sha, start, MappingProxyType(stages))


class ScaffoldHarness:
    """Host-only API; no action execution. Guardian approval is mandatory at every gate."""

    def __init__(self, manifest, *, trusted_event_sources, ack_roles, guardian_roles,
                 trusted_orchestrator_sources, approved_review_refs, max_cards=32, max_attempts=128):
        if any(type(n) is not int or n < 1 for n in (max_cards, max_attempts)):
            raise ValueError("limits must be positive integers")
        if set(ack_roles) & set(guardian_roles):
            raise ValueError("agent and guardian identities must be distinct")
        self.manifest = manifest
        self.readers = frozenset(trusted_event_sources)
        self.ack_roles = MappingProxyType(dict(ack_roles))
        self.guardian_roles = MappingProxyType(dict(guardian_roles))
        self.orchestrators = frozenset(trusted_orchestrator_sources)
        self.review_refs = frozenset(approved_review_refs)
        self.max_cards = max_cards
        self.max_attempts = max_attempts
        self.runs = {}

    def start_run(self, run_id):
        if not safe_id(run_id) or run_id in self.runs:
            raise ValueError("invalid or used run ID")
        self.runs[run_id] = Run(self.manifest.start)

    def update_review_context(self, run_id, context, *, source_id):
        r = self.runs[run_id]
        if not safe_id(source_id) or source_id not in self.orchestrators:
            raise PermissionError("untrusted orchestrator")
        if r.stopped or r.complete:
            raise ValueError("run closed")
        if not isinstance(context, ReviewContext) or type(context.revision) is not int or context.revision < 1:
            raise ValueError("invalid review revision")
        if r.review and context.revision <= r.review.revision:
            raise ValueError("revision must increase")
        if not safe_id(context.approval_ref) or context.approval_ref not in self.review_refs:
            raise PermissionError("unapproved review reference")
        if (not isinstance(context.checks, tuple) or not context.checks or not all(
            isinstance(x, str) and x.strip() for x in (context.goal, context.provenance, *context.checks)
        )):
            raise ValueError("review goal, checks and provenance required")
        r.review = context
        r.candidate = None
        r.review_sha = hashlib.sha256(json.dumps(context.__dict__, sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()
        r.trace.append({"status": "REVIEW_UPDATED", "revision": context.revision,
                        "sha256": r.review_sha, "source_id": source_id, "approval_ref": context.approval_ref})
        return r.review_sha

    def acknowledge_stage(self, run_id, *, stage_id, delivery_event_id, ack_ref, source_id):
        r = self.runs[run_id]
        p = r.pending
        if r.stopped or r.complete:
            return "RUN_CLOSED"
        if not safe_id(source_id) or source_id not in self.ack_roles:
            return "UNTRUSTED_ACK_SOURCE"
        if not p or (stage_id, delivery_event_id) != (p.stage_id, p.event_id):
            return "ACK_MISMATCH"
        if self.ack_roles[source_id] != p.role:
            return "ROLE_MISMATCH"
        if not safe_id(ack_ref):
            return "INVALID_ACK"
        if r.ack_ref:
            return "DUPLICATE_ACK" if (r.ack_ref, r.ack_source) == (ack_ref, source_id) else "ACK_REUSE"
        r.ack_ref, r.ack_source = ack_ref, source_id
        r.trace.append({"status": "ACKNOWLEDGED", "stage_id": stage_id,
                        "delivery_event_id": delivery_event_id, "ack_ref": ack_ref, "source_id": source_id})
        return "ACKNOWLEDGED"

    def submit_review(self, run_id, review, *, source_id):
        """Record an immutable attempt. Its work bytes must be the next gate bytes."""
        r = self.runs[run_id]
        p = r.pending
        if r.stopped or r.complete:
            return "RUN_CLOSED"
        if not r.ack_ref:
            return "ACK_REQUIRED"
        if source_id != r.ack_source:
            return "REVIEW_SOURCE_MISMATCH"
        if not p.checks:
            return "REVIEW_NOT_CONFIGURED"
        if not isinstance(review, SelfReview) or (
            review.run_id, review.stage_id, review.delivery_event_id, review.ack_ref
        ) != (run_id, p.stage_id, p.event_id, r.ack_ref):
            return "REVIEW_BINDING_MISMATCH"
        if review.review_context_sha256 != p.review_context_sha256 or (
            p.review_context and p.review_context_sha256 != r.review_sha
        ):
            return "REVIEW_CARD_STALE"
        if (not safe_id(review.attempt_ref) or not digest_ok(review.work_sha256)
                or not _valid_findings(review.findings, p.checks)):
            return "INVALID_REVIEW"
        previous = r.attempts.get(review.attempt_ref)
        if previous:
            return "DUPLICATE_ATTEMPT" if previous == review else "ATTEMPT_ID_REUSE"
        if len(r.attempts) >= self.max_attempts:
            r.stopped = True
            r.trace.append({"status": "ATTEMPT_LIMIT", "stage_id": p.stage_id})
            return "ATTEMPT_LIMIT"
        r.attempts[review.attempt_ref] = review
        ready = all(f.verdict == "pass" for f in review.findings)
        r.candidate = review if ready else None
        status = "REVIEW_SUBMITTED" if ready else "REWORK_REQUIRED"
        r.trace.append(dict(status=status, stage_id=p.stage_id, delivery_event_id=p.event_id,
                            source_id=source_id, ack_ref=r.ack_ref, attempt_ref=review.attempt_ref,
                            work_sha256=review.work_sha256, findings=_summary(review.findings)))
        return status

    def stop(self, run_id, *, actor_ref):
        if not safe_id(actor_ref):
            raise ValueError("invalid actor")
        r = self.runs[run_id]
        r.stopped = True
        r.trace.append({"status": "STOPPED_BY_OPERATOR", "actor_ref": actor_ref})

    def _approval(self, run_id, r, event):
        p, proof = r.pending, event.guardian
        if not r.ack_ref:
            return "ACK_REQUIRED"
        if not isinstance(proof, GuardianEvidence):
            return "GUARDIAN_APPROVAL_REQUIRED" if proof is None else "INVALID_GUARDIAN_EVIDENCE"
        if (proof.run_id, proof.stage_id, proof.delivery_event_id, proof.ack_ref) != (
                run_id, p.stage_id, p.event_id, r.ack_ref):
            return "GUARDIAN_BINDING_MISMATCH"
        if not safe_id(proof.guardian_id) or proof.guardian_id not in self.guardian_roles:
            return "UNTRUSTED_GUARDIAN"
        if proof.guardian_id == r.ack_source or self.guardian_roles[proof.guardian_id] == p.role:
            return "SELF_APPROVAL_DENIED"
        if not safe_id(proof.evidence_ref):
            return "INVALID_EVIDENCE_REF"
        if (proof.card_artifact_sha256, proof.gate_artifact_sha256) != (p.artifact_sha256, event.artifact_sha256):
            return "ARTIFACT_MISMATCH"
        revision = r.review.revision if r.review else 0
        if type(proof.review_revision) is not int or (proof.review_revision, proof.review_context_sha256) != (
                revision, r.review_sha):
            return "STALE_GUARDIAN_APPROVAL"
        if self.manifest.stages[p.stage_id].review_card and p.review_context_sha256 != r.review_sha:
            return "REVIEW_CARD_STALE"
        if p.checks:
            if r.candidate is None:
                return "SELF_REVIEW_REQUIRED"
            if (proof.attempt_ref, event.artifact_sha256) != (
                    r.candidate.attempt_ref, r.candidate.work_sha256):
                return "CANDIDATE_MISMATCH"
            if not _valid_findings(proof.findings, p.checks):
                return "INVALID_GUARDIAN_FINDINGS"
            if proof.decision == "rejected" or (
                    proof.decision == "approved" and any(f.verdict != "pass" for f in proof.findings)):
                r.candidate = None
                return "GUARDIAN_REJECTED"
        if proof.decision != "approved":
            return "GUARDIAN_REJECTED" if proof.decision == "rejected" else "INVALID_GUARDIAN_DECISION"
        return None

    def on_read(self, run_id, event):
        r = self.runs[run_id]
        if not isinstance(event, ReadEvent):
            raise TypeError("ReadEvent required")
        def deny(status):
            return self._record(r, Delivery(status, run_id, event.event_id), event)
        if not safe_id(event.event_id):
            return deny("INVALID_EVENT_ID")
        if not safe_id(event.source_id) or event.source_id not in self.readers:
            return deny("UNTRUSTED_READER")
        if not safe_name(event.filename):
            return deny("INVALID_FILENAME")
        if not digest_ok(event.artifact_sha256):
            return deny("INVALID_ARTIFACT_DIGEST")
        if event.signal is not None and not safe_id(event.signal):
            return deny("INVALID_SIGNAL")
        if event.event_id in r.seen:
            return deny("DUPLICATE_EVENT" if r.seen[event.event_id] == event else "EVENT_ID_REUSE")
        r.seen[event.event_id] = event
        if r.stopped:
            return deny("STOPPED")
        if r.complete:
            return deny("CHAIN_COMPLETE")
        p = r.pending
        refresh = bool(p and self.manifest.stages[p.stage_id].review_card and
                       p.review_context_sha256 != r.review_sha and
                       event.filename == self.manifest.stages[p.stage_id].trigger_filename and event.guardian is None)
        if refresh:
            stage = self.manifest.stages[p.stage_id]
            if stage.trigger_signal and event.signal != stage.trigger_signal:
                return deny("SIGNAL_MISMATCH")
            if p.checks and event.artifact_sha256 != p.artifact_sha256:
                return deny("ARTIFACT_MISMATCH")
        elif r.next_stage is None:
            if not p or event.filename != self.manifest.stages[p.stage_id].trigger_filename:
                return deny("NO_MATCH")
            if p.checks and event.signal != "finish":
                return deny("SIGNAL_MISMATCH")
            failure = self._approval(run_id, r, event)
            if failure:
                return deny(failure)
            r.complete, r.pending, r.ack_ref, r.ack_source = True, None, None, None
            r.candidate = None
            return self._record(r, Delivery("CHAIN_COMPLETE", run_id, event.event_id), event, accepted=p)
        else:
            stage = self.manifest.stages[r.next_stage]
            if event.filename != stage.trigger_filename:
                return deny("NO_MATCH")
            if stage.trigger_signal and event.signal != stage.trigger_signal:
                return deny("SIGNAL_MISMATCH")
            if p:
                failure = self._approval(run_id, r, event)
                if failure:
                    return deny(failure)
            elif event.guardian is not None:
                return deny("UNEXPECTED_GUARDIAN_EVIDENCE")
        if r.cards >= self.max_cards:
            r.stopped = True
            return deny("CARD_LIMIT")
        if stage.review_card and not r.review:
            return deny("REVIEW_CONTEXT_REQUIRED")
        card = Delivery("REFRESHED" if refresh else "DELIVERED", run_id, event.event_id,
                        stage.id, stage.agent_role, stage.instruction, stage.owner_approval_ref,
                        stage.provenance, self.manifest.sha256, event.artifact_sha256,
                        r.review if stage.review_card else None, r.review_sha if stage.review_card else None,
                        stage.checks + (r.review.checks if stage.checks and stage.review_card else ()))
        r.cards += 1
        r.candidate = None
        r.pending, r.next_stage, r.ack_ref, r.ack_source = card, stage.next_stage_id, None, None
        return self._record(r, card, event, accepted=None if refresh else p)

    def trace(self, run_id):
        return [dict(x) for x in self.runs[run_id].trace]

    def _record(self, r, d, event, *, accepted=None):
        row = {"status": d.status}
        if safe_id(d.event_id):
            row["event_id"] = d.event_id
        if safe_id(event.source_id):
            row["source_id"] = event.source_id
        if safe_name(event.filename):
            row["filename"] = event.filename
        if digest_ok(event.artifact_sha256):
            row["artifact_sha256"] = event.artifact_sha256
        if safe_id(event.signal):
            row["signal"] = event.signal
        proof = event.guardian
        # A supplied decision (or another read after closure) is not an accepted gate.
        if accepted:
            row.update(accepted_stage_id=accepted.stage_id, ack_ref=proof.ack_ref,
                       accepted_manifest_sha256=accepted.manifest_sha256,
                       accepted_review_sha256=proof.review_context_sha256)
        if (accepted and accepted.checks) or (d.status == "GUARDIAN_REJECTED"
                                              and r.pending and r.pending.checks):
            row.update(attempt_ref=proof.attempt_ref, guardian_findings=_summary(proof.findings))
        if isinstance(proof, GuardianEvidence):
            for k in ("guardian_id", "evidence_ref", "delivery_event_id"):
                v = getattr(proof, k)
                if safe_id(v):
                    row[k] = v
            if proof.decision in ("approved", "rejected"):
                row["decision"] = proof.decision
        if d.stage_id:
            row.update(stage_id=d.stage_id, role=d.role, manifest_sha256=d.manifest_sha256)
        if d.review_context:
            row.update(review_revision=d.review_context.revision, review_sha256=d.review_context_sha256)
        r.trace.append(row)
        return d
