import hashlib
import json
import unittest
from dataclasses import replace
from scaffold_manager import (
    GuardianEvidence, ManifestError, ReadEvent, ReviewContext,
    ScaffoldHarness, load_trusted_manifest,
)
A, B, C = "a" * 64, "b" * 64, "c" * 64
APPROVALS = {"A1", "A2", "A3"}


def rows():
    return [
        dict(id="a", trigger_filename="01-context.json", agent_role="intake",
             instruction="Review facts only.", next_stage_id="b", owner_approval_ref="A1", provenance="test only"),
        dict(id="b", trigger_filename="02-work.json", agent_role="builder",
             instruction="Stay in approved scope.", next_stage_id="c", owner_approval_ref="A2", provenance="test only"),
        dict(id="c", trigger_filename="03-review.json", agent_role="reviewer",
             instruction="Systematically review work; report differences.", next_stage_id=None,
             owner_approval_ref="A3", provenance="test only", review_card=True),
    ]


def raw(items=None):
    return json.dumps(dict(schema_version=1, manifest_id="demo", start_stage_id="a",
                           stages=rows() if items is None else items)).encode()


class Tests(unittest.TestCase):
    def make(self, **kw):
        data = raw()
        manifest = load_trusted_manifest(data, source_id="manifest", allowed_source_ids={"manifest"},
                                         pinned_sha256=hashlib.sha256(data).hexdigest(), approved_owner_refs=APPROVALS)
        h = ScaffoldHarness(manifest, trusted_event_sources={"reader"},
                            ack_roles={"intake-adapter": "intake", "builder-adapter": "builder", "review-adapter": "reviewer"},
                            guardian_roles={"guardian": "independent", "bad-guardian": "intake"},
                            trusted_orchestrator_sources={"orchestrator"}, approved_review_refs={"R1", "R2"}, **kw)
        h.start_run("r")
        return h

    def ev(self, id, name, sha=A, proof=None, source="reader"):
        return ReadEvent(id, source, name, sha, proof)

    def ack(self, h, stage, event, source, ref):
        return h.acknowledge_stage("r", stage_id=stage, delivery_event_id=event, ack_ref=ref, source_id=source)

    def evidence(self, stage, event, ack, card_sha, gate_sha, revision=0, review_sha=None,
                 decision="approved", guardian="guardian"):
        return GuardianEvidence("r", stage, event, ack, guardian, decision, card_sha, gate_sha, revision, review_sha, "proof")

    def first(self, h):
        self.assertEqual(h.on_read("r", self.ev("e1", "01-context.json")).status, "DELIVERED")
        self.assertEqual(self.ack(h, "a", "e1", "intake-adapter", "ack-a"), "ACKNOWLEDGED")

    def second(self, h):
        self.first(h)
        p = self.evidence("a", "e1", "ack-a", A, B)
        self.assertEqual(h.on_read("r", self.ev("e2", "02-work.json", B, p)).stage_id, "b")
        self.assertEqual(self.ack(h, "b", "e2", "builder-adapter", "ack-b"), "ACKNOWLEDGED")

    def review(self, h, rev=1):
        return h.update_review_context("r", ReviewContext(rev, "goal " + str(rev), ("check scope",),
                                       "R" + str(rev), "fixture"), source_id="orchestrator")

    def third(self, h):
        self.second(h)
        revsha = self.review(h)
        p = self.evidence("b", "e2", "ack-b", B, C, 1, revsha)
        d = h.on_read("r", self.ev("e3", "03-review.json", C, p))
        self.assertEqual(d.stage_id, "c")
        self.assertEqual(d.review_context.revision, 1)
        self.assertEqual(self.ack(h, "c", "e3", "review-adapter", "ack-c"), "ACKNOWLEDGED")
        return revsha

    def test_hard_gated_sequence_and_terminal(self):
        h = self.make()
        rs = self.third(h)
        self.assertEqual(h.on_read("r", self.ev("e4", "03-review.json", C)).status, "GUARDIAN_APPROVAL_REQUIRED")
        p = self.evidence("c", "e3", "ack-c", C, C, 1, rs, decision="rejected")
        self.assertEqual(h.on_read("r", self.ev("e5", "03-review.json", C, p)).status, "GUARDIAN_REJECTED")
        self.assertFalse(h.runs["r"].complete)
        self.assertEqual(h.on_read("r", self.ev("e6", "03-review.json", C, replace(p, decision="approved"))).status,
                         "CHAIN_COMPLETE")
        self.assertTrue(h.runs["r"].complete)

    def test_missing_rejected_or_wrong_artifact_does_not_advance(self):
        h = self.make()
        self.first(h)
        self.assertEqual(h.on_read("r", self.ev("e2", "02-work.json", B)).status, "GUARDIAN_APPROVAL_REQUIRED")
        p = self.evidence("a", "e1", "ack-a", A, B, decision="rejected")
        self.assertEqual(h.on_read("r", self.ev("e3", "02-work.json", B, p)).status, "GUARDIAN_REJECTED")
        p = replace(p, decision="approved")
        self.assertEqual(h.on_read("r", self.ev("e4", "02-work.json", C, p)).status, "ARTIFACT_MISMATCH")
        self.assertEqual(h.on_read("r", self.ev("wrong-card", "02-work.json", B, replace(p, card_artifact_sha256=C))).status,
                         "ARTIFACT_MISMATCH")
        self.assertEqual(h.on_read("r", self.ev("e5", "02-work.json", B, p)).stage_id, "b")

    def test_independent_guardian_and_bound_receipt(self):
        h = self.make()
        self.first(h)
        p = self.evidence("a", "e1", "ack-a", A, B)
        for i, (changed, status) in enumerate([
            (replace(p, guardian_id="intake-adapter"), "UNTRUSTED_GUARDIAN"),
            (replace(p, guardian_id="bad-guardian"), "SELF_APPROVAL_DENIED"),
            (replace(p, run_id="wrong"), "GUARDIAN_BINDING_MISMATCH"),
            (replace(p, delivery_event_id="wrong"), "GUARDIAN_BINDING_MISMATCH"),
            (replace(p, stage_id="wrong"), "GUARDIAN_BINDING_MISMATCH"),
            (replace(p, ack_ref="wrong"), "GUARDIAN_BINDING_MISMATCH"),
        ]):
            self.assertEqual(h.on_read("r", self.ev("bad" + str(i), "02-work.json", B, changed)).status, status)
        self.assertEqual(h.on_read("r", self.ev("good", "02-work.json", B, p)).stage_id, "b")

    def test_stale_guardian_and_refreshed_review_card(self):
        h = self.make()
        old = self.third(h)
        new = self.review(h, 2)
        p = self.evidence("c", "e3", "ack-c", C, C, 1, old)
        self.assertEqual(h.on_read("r", self.ev("e4", "03-review.json", C, p)).status, "STALE_GUARDIAN_APPROVAL")
        self.assertEqual(h.on_read("r", self.ev("e5", "03-review.json", C,
                          replace(p, review_revision=2, review_context_sha256=new))).status, "REVIEW_CARD_STALE")
        fresh = h.on_read("r", self.ev("e6", "03-review.json", C))
        self.assertEqual((fresh.status, fresh.review_context.revision), ("REFRESHED", 2))
        self.assertEqual(fresh.instruction, rows()[-1]["instruction"])
        self.assertEqual(self.ack(h, "c", "e3", "review-adapter", "wrong"), "ACK_MISMATCH")
        self.assertEqual(self.ack(h, "c", "e6", "review-adapter", "ack-new"), "ACKNOWLEDGED")
        q = self.evidence("c", "e6", "ack-new", C, C, 2, new)
        self.assertEqual(h.on_read("r", self.ev("e7", "03-review.json", C, q)).status, "CHAIN_COMPLETE")

    def test_ack_order_and_role(self):
        h = self.make()
        h.on_read("r", self.ev("e1", "01-context.json"))
        p = self.evidence("a", "e1", "ack-a", A, B)
        self.assertEqual(h.on_read("r", self.ev("e2", "02-work.json", B, p)).status, "ACK_REQUIRED")
        self.assertEqual(self.ack(h, "a", "e1", "builder-adapter", "ack-a"), "ROLE_MISMATCH")
        self.assertEqual(self.ack(h, "a", "e1", "intake-adapter", "ack-a"), "ACKNOWLEDGED")
        self.assertEqual(h.on_read("r", self.ev("e3", "03-review.json", B, p)).status, "NO_MATCH")
        self.assertEqual(h.on_read("r", self.ev("e4", "02-work.json", B, p)).stage_id, "b")

    def test_malicious_inputs_malformed_proof_and_dedup(self):
        h = self.make()
        self.assertEqual(h.on_read("r", self.ev("e1", "01-context.json", source="outside")).status, "UNTRUSTED_READER")
        self.assertEqual(h.on_read("r", self.ev("e1", "01-context.json")).stage_id, "a")
        self.assertEqual(h.on_read("r", self.ev("e1", "01-context.json")).status, "DUPLICATE_EVENT")
        self.assertEqual(h.on_read("r", self.ev("e1", "02-work.json")).status, "EVENT_ID_REUSE")
        self.assertEqual(h.on_read("r", self.ev("bad", "../02-work.json")).status, "INVALID_FILENAME")
        self.assertEqual(h.on_read("r", self.ev("bad2", "02-work.json", "not-sha")).status, "INVALID_ARTIFACT_DIGEST")
        self.ack(h, "a", "e1", "intake-adapter", "ack-a")
        self.assertEqual(h.on_read("r", self.ev("bad3", "02-work.json", B, {"fake": "proof"})).status,
                         "INVALID_GUARDIAN_EVIDENCE")

    def test_manifest_pins_cycles_and_approval(self):
        for kind in ("cycle", "owner", "orphan", "pin"):
            r = rows()
            if kind == "cycle":
                r[-1]["next_stage_id"] = "a"
            if kind == "owner":
                r[0]["owner_approval_ref"] = "unknown"
            if kind == "orphan":
                r[0]["next_stage_id"] = None
            data = raw(r)
            pin = "0" * 64 if kind == "pin" else hashlib.sha256(data).hexdigest()
            with self.subTest(kind=kind), self.assertRaises(ManifestError):
                load_trusted_manifest(data, source_id="manifest", allowed_source_ids={"manifest"},
                                      pinned_sha256=pin, approved_owner_refs=APPROVALS)

    def test_review_context_is_scoped_and_trusted(self):
        h = self.make()
        with self.assertRaises(PermissionError):
            h.update_review_context("r", ReviewContext(1, "goal", ("check",), "R1", "fixture"), source_id="outside")
        self.review(h)
        h.start_run("other")
        self.assertIsNone(h.runs["other"].review)
        with self.assertRaises(ValueError):
            self.review(h)

    def test_stop_and_card_limit(self):
        h = self.make()
        h.stop("r", actor_ref="operator")
        self.assertEqual(h.on_read("r", self.ev("e1", "01-context.json")).status, "STOPPED")
        h = self.make(max_cards=1)
        self.first(h)
        p = self.evidence("a", "e1", "ack-a", A, B)
        self.assertEqual(h.on_read("r", self.ev("e2", "02-work.json", B, p)).status, "CARD_LIMIT")


if __name__ == "__main__":
    unittest.main()
