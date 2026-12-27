import json
import unittest
from dataclasses import replace
from pathlib import Path

from examples.handoff import build, demo, digest, encode, findings, save_signal
from scaffold_manager import (Finding, GuardianEvidence, ManifestError, ReadEvent,
                              ReviewContext, SelfReview, load_trusted_manifest)

INPUT = digest(b"observation")
WORK = digest(b"proposal")
OK = findings("worker", [True, True])
OBS = findings("guardian", [True, True])


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.h = build()
        self.open = ReadEvent("e1", "host", "draft.json", INPUT, signal="save.unconfirmed")
        self.review = SelfReview("demo", "recover", "e1", "a", "try1", WORK, OK)
        self.proof = GuardianEvidence("demo", "recover", "e1", "a", "inspector", "approved",
                                      INPUT, WORK, 0, None, "proof", "try1", OBS)

    def read(self, event):
        return self.h.on_read("demo", event)

    def ack(self, actor="op", ref="a"):
        card = self.h.runs["demo"].pending
        return self.h.acknowledge_stage("demo", stage_id=card.stage_id,
                                        delivery_event_id=card.event_id,
                                        ack_ref=ref, source_id=actor)

    def start(self):
        self.assertEqual(self.read(self.open).status, "DELIVERED")
        self.assertEqual(self.ack(), "ACKNOWLEDGED")

    def submit(self, **kw):
        return self.h.submit_review("demo", replace(self.review, **kw), source_id="op")

    def gate(self, event, **kw):
        proof = replace(self.proof, **kw)
        return self.read(ReadEvent(event, "host", "handoff.json", proof.gate_artifact_sha256,
                                   proof, "handoff.ready")).status

    def context(self, n):
        return self.h.update_review_context("demo", ReviewContext(
            n, "goal", ("check" + str(n),), "fixture.goal", "test"), source_id="controller")

    def test_schema_guards(self):
        doc = json.loads((Path(__file__).parents[1] / "examples/browser.json").read_bytes())
        for v, changes in [(1, {}), (True, {}), (2, {"trigger_signal": "finish"}),
                           (2, {"trigger_signal": None}), (2, {"checks": ["", "b"]}),
                           (2, {"checks": "x"}), (2, {"checks": ["a", "a"]}), (2, {"checks": []})]:
            raw = encode(dict(doc, schema_version=v,
                              stages=[dict(doc["stages"][0], **changes)] + doc["stages"][1:]))
            with self.subTest(changes=changes), self.assertRaises(ManifestError):
                load_trusted_manifest(raw, source_id="s", allowed_source_ids={"s"},
                                      pinned_sha256=digest(raw),
                                      approved_owner_refs={x["owner_approval_ref"] for x in doc["stages"]})

    def test_same_filename_near_miss_and_replay(self):
        for i, value in enumerate([None, save_signal(attempted=True, receipt=True),
                                   save_signal(attempted=False, receipt=False)]):
            event = replace(self.open, event_id=f"foil{i}", signal=value)
            self.assertEqual(self.read(event).status, "SIGNAL_MISMATCH")
            self.assertEqual(self.read(event).status, "DUPLICATE_EVENT")
            self.assertEqual(self.read(replace(event, signal=self.open.signal)).status, "EVENT_ID_REUSE")
        self.assertEqual(self.read(replace(self.open, signal="bad value")).status, "INVALID_SIGNAL")
        self.assertEqual(self.h.runs["demo"].cards, 0)
        self.start()
        self.assertEqual(self.read(self.open).status, "DUPLICATE_EVENT")
        self.assertEqual(self.h.runs["demo"].cards, 1)

    def test_review_requires_correct_worker_and_binding(self):
        self.read(self.open)
        self.assertEqual(self.submit(), "ACK_REQUIRED")
        self.ack()
        self.assertEqual(self.h.submit_review("demo", self.review, source_id="co"),
                         "REVIEW_SOURCE_MISMATCH")
        for key in ("run_id", "delivery_event_id", "ack_ref", "stage_id"):
            self.assertEqual(self.submit(**{key: "wrong"}), "REVIEW_BINDING_MISMATCH")
        self.assertEqual(self.gate("blocked"), "SELF_REVIEW_REQUIRED")

    def test_exact_checklist_coverage_and_supersession(self):
        self.start()
        for bad in [(), OK[:1], OK[::-1], (OK[0], OK[0]), ("pass", "pass"),
                    (replace(OK[0], number=True), OK[1]), (replace(OK[0], evidence_ref=""), OK[1]),
                    (replace(OK[0], verdict="probably"), OK[1])]:
            self.assertEqual(self.submit(findings=bad), "INVALID_REVIEW")
        self.assertEqual(self.submit(), "REVIEW_SUBMITTED")
        self.assertEqual(self.submit(), "DUPLICATE_ATTEMPT")
        self.assertEqual(self.submit(work_sha256=INPUT), "ATTEMPT_ID_REUSE")
        for state in ("unknown", "fail"):
            self.assertEqual(self.submit(attempt_ref=state, findings=(OK[0], Finding(2, state, "ref"))),
                             "REWORK_REQUIRED")
            self.assertEqual(self.submit(), "DUPLICATE_ATTEMPT")
            self.assertEqual(self.gate(state), "SELF_REVIEW_REQUIRED")

    def test_guardian_must_review_exact_candidate(self):
        self.start()
        self.submit()
        self.assertEqual(self.gate("other", gate_artifact_sha256=INPUT), "CANDIDATE_MISMATCH")
        self.assertEqual(self.gate("old", attempt_ref="try2"), "CANDIDATE_MISMATCH")
        self.assertEqual(self.gate("omit", findings=OBS[:1]), "INVALID_GUARDIAN_FINDINGS")
        self.assertEqual(self.gate("wrong", findings=OBS[::-1]), "INVALID_GUARDIAN_FINDINGS")
        self.assertEqual(self.gate("denied", findings=findings("audit", [True, False])), "GUARDIAN_REJECTED")
        self.assertEqual(self.gate("replay"), "SELF_REVIEW_REQUIRED")
        self.assertEqual(self.submit(attempt_ref="try2"), "REVIEW_SUBMITTED")
        self.assertEqual(self.gate("new", attempt_ref="try2"), "DELIVERED")
        self.assertEqual([x["accepted_stage_id"] for x in self.h.trace("demo")
                          if "accepted_stage_id" in x], ["recover"])

    def test_revised_context_invalidates_candidate_even_on_ordinary_stage(self):
        self.start()
        self.submit()
        sha = self.context(1)
        self.assertEqual(self.gate("stale"), "STALE_GUARDIAN_APPROVAL")
        self.assertEqual(self.gate("relabel", review_revision=1, review_context_sha256=sha),
                         "SELF_REVIEW_REQUIRED")

    def test_refresh_and_terminal_replay(self):
        self.start()
        self.submit()
        self.gate("e2")
        self.ack("co", "b")
        sha = self.context(1)
        second = SelfReview("demo", "transfer", "e2", "b", "b1", WORK, OK)
        self.h.submit_review("demo", second, source_id="co")
        proof = replace(self.proof, stage_id="transfer", delivery_event_id="e2", ack_ref="b",
                        attempt_ref="b1", card_artifact_sha256=WORK, review_revision=1,
                        review_context_sha256=sha)
        card = self.read(ReadEvent("e3", "host", "report.json", WORK, proof, "report.ready"))
        self.assertEqual(card.checks, ("No successful save is claimed.", "check1"))
        self.ack("rep", "c")
        old = SelfReview("demo", "report", "e3", "c", "c1", WORK, OK, sha)
        self.assertEqual(self.h.submit_review("demo", old, source_id="rep"), "REVIEW_SUBMITTED")
        sha2 = self.context(2)
        self.assertEqual(self.h.submit_review("demo", old, source_id="rep"), "REVIEW_CARD_STALE")
        refresh = ReadEvent("refresh", "host", "report.json", WORK, signal="report.ready")
        self.assertEqual(self.read(replace(refresh, event_id="x", artifact_sha256=INPUT)).status,
                         "ARTIFACT_MISMATCH")
        fresh = self.read(refresh)
        self.assertEqual((fresh.status, fresh.checks[-1]), ("REFRESHED", "check2"))
        last = replace(proof, stage_id="report", delivery_event_id="refresh", ack_ref="d",
                       attempt_ref="d1", review_revision=2, review_context_sha256=sha2)
        gate = ReadEvent("close", "host", "report.json", WORK, last, "finish")
        self.assertEqual(self.read(replace(gate, event_id="early")).status, "ACK_REQUIRED")
        self.ack("rep", "d")
        self.assertEqual(self.read(replace(gate, event_id="skip")).status, "SELF_REVIEW_REQUIRED")
        attempt = replace(old, delivery_event_id="refresh", ack_ref="d", attempt_ref="d1",
                          review_context_sha256=sha2)
        self.assertEqual(self.h.submit_review("demo", attempt, source_id="rep"), "REVIEW_SUBMITTED")
        self.assertEqual(self.read(replace(gate, event_id="wrong", signal=None)).status, "SIGNAL_MISMATCH")
        self.assertEqual(self.read(gate).status, "CHAIN_COMPLETE")
        self.assertEqual(self.read(gate).status, "DUPLICATE_EVENT")
        self.read(replace(gate, event_id="after"))
        self.assertEqual(sum(row.get("accepted_stage_id") == "report"
                             for row in self.h.trace("demo")), 1)

    def test_attempt_budget_does_not_count_replays(self):
        self.h = build(max_attempts=1)
        self.start()
        self.assertEqual(self.submit(), "REVIEW_SUBMITTED")
        self.assertEqual(self.submit(), "DUPLICATE_ATTEMPT")
        self.assertEqual(self.submit(attempt_ref="two"), "ATTEMPT_LIMIT")
        self.assertEqual(self.gate("next"), "STOPPED")

    def test_scripted_demo(self):
        trace = demo()
        self.assertEqual([row["attempt_ref"] for row in trace if "accepted_stage_id" in row],
                         ["try2", "transfer1", "report1"])
        self.assertEqual([row["attempt_ref"] for row in trace if row["status"] == "GUARDIAN_REJECTED"],
                         ["try1"])
        self.assertNotIn("D7", json.dumps(trace))
