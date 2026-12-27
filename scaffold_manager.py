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


@dataclass(frozen=True)
class ReadEvent:
    event_id: str
    source_id: str
    filename: str
    artifact_sha256: str
    guardian: Optional[GuardianEvidence] = None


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
    if not isinstance(doc, dict) or doc.get("schema_version") != 1:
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
        stages[sid] = Stage(sid, fn, role, ins, nxt, approval, prov, review)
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
                 trusted_orchestrator_sources, approved_review_refs, max_cards=32):
        if max_cards < 1:
            raise ValueError("max_cards must be positive")
        if set(ack_roles) & set(guardian_roles):
            raise ValueError("agent and guardian identities must be distinct")
        self.manifest = manifest
        self.readers = frozenset(trusted_event_sources)
        self.ack_roles = MappingProxyType(dict(ack_roles))
        self.guardian_roles = MappingProxyType(dict(guardian_roles))
        self.orchestrators = frozenset(trusted_orchestrator_sources)
        self.review_refs = frozenset(approved_review_refs)
        self.max_cards = max_cards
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
        elif r.next_stage is None:
            if not p or event.filename != self.manifest.stages[p.stage_id].trigger_filename:
                return deny("NO_MATCH")
            failure = self._approval(run_id, r, event)
            if failure:
                return deny(failure)
            r.complete, r.pending, r.ack_ref, r.ack_source = True, None, None, None
            return deny("CHAIN_COMPLETE")
        else:
            stage = self.manifest.stages[r.next_stage]
            if event.filename != stage.trigger_filename:
                return deny("NO_MATCH")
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
                        r.review if stage.review_card else None, r.review_sha if stage.review_card else None)
        r.cards += 1
        r.pending, r.next_stage, r.ack_ref, r.ack_source = card, stage.next_stage_id, None, None
        return self._record(r, card, event)

    def trace(self, run_id):
        return [dict(x) for x in self.runs[run_id].trace]

    def _record(self, r, d, event):
        row = {"status": d.status}
        if safe_id(d.event_id):
            row["event_id"] = d.event_id
        if safe_id(event.source_id):
            row["source_id"] = event.source_id
        if safe_name(event.filename):
            row["filename"] = event.filename
        if digest_ok(event.artifact_sha256):
            row["artifact_sha256"] = event.artifact_sha256
        proof = event.guardian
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
