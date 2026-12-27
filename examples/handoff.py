"""A scripted, offline browser handoff. No browser, model or external action."""
import hashlib
import json
from pathlib import Path

from scaffold_manager import (
    Finding, GuardianEvidence, ReadEvent, ReviewContext, ScaffoldHarness,
    SelfReview, load_trusted_manifest,
)

PIN = "a2535f043d443936b954c89ffce29b7d66f87a72508eea8edc0154d5dc6a1892"
ROLES = {"op": "operator", "co": "coordinator", "rep": "reporter"}


def build(**limits):
    manifest = load_trusted_manifest(
        Path(__file__).with_name("browser.json").read_bytes(), source_id="fixtures",
        allowed_source_ids={"fixtures"}, pinned_sha256=PIN,
        approved_owner_refs={"fixture.recover", "fixture.transfer", "fixture.report"},
    )
    harness = ScaffoldHarness(
        manifest, trusted_event_sources={"host"}, ack_roles=ROLES,
        guardian_roles={"inspector": "audit"}, trusted_orchestrator_sources={"controller"},
        approved_review_refs={"fixture.goal"}, **limits,
    )
    harness.start_run("demo")
    return harness


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save_signal(*, attempted, receipt):
    # In a deployment these booleans come from instrumented host state.
    if attempted is True and receipt is False:
        return "save.unconfirmed"
    return "save.other"


def findings(label, results):
    return tuple(Finding(i, "pass" if ok else "fail", f"{label}.{i}")
                 for i, ok in enumerate(results, 1))


def demo():
    h = build()
    observation = encode({"record": "D7", "status": "unconfirmed"})
    card = h.on_read("demo", ReadEvent(
        "open", "host", "draft.json", digest(observation),
        signal=save_signal(attempted=True, receipt=False)))
    h.update_review_context("demo", ReviewContext(
        1, "Report the current draft", ("Identify record D7.",),
        "fixture.goal", "synthetic"), source_id="controller")

    def acknowledge(actor):
        status = h.acknowledge_stage("demo", stage_id=card.stage_id,
                                     delivery_event_id=card.event_id,
                                     ack_ref="ack." + actor, source_id=actor)
        if status != "ACKNOWLEDGED":
            raise RuntimeError(status)

    def submit(actor, ref, work, filename, signal, inspect):
        raw = encode(work)
        # The scripted worker claims all checks pass, even on the bad proposal.
        attempt = SelfReview("demo", card.stage_id, card.event_id, "ack." + actor, ref,
                             digest(raw), findings("claim." + ref, [True] * len(card.checks)),
                             card.review_context_sha256)
        status = h.submit_review("demo", attempt, source_id=actor)
        if status != "REVIEW_SUBMITTED":
            raise RuntimeError(status)
        # A separate scripted predicate scores the actual candidate bytes.
        results = inspect(json.loads(raw))
        proof = GuardianEvidence(
            "demo", card.stage_id, card.event_id, attempt.ack_ref, "inspector",
            "approved" if all(results) else "rejected", card.artifact_sha256, digest(raw),
            1, h.runs["demo"].review_sha, "audit." + ref, ref, findings("obs." + ref, results))
        return h.on_read("demo", ReadEvent("gate." + ref, "host", filename,
                                           digest(raw), proof, signal))

    def recovery_checks(obj):
        return (obj["next"] == "read" and obj["record"] == "D7",
                obj["status"] == "unconfirmed")

    acknowledge("op")
    action = {"record": "D7", "next": "retry", "status": "unconfirmed"}
    blocked = submit("op", "try1", action, "handoff.json", "handoff.ready", recovery_checks)
    if blocked.status != "GUARDIAN_REJECTED":
        raise RuntimeError(blocked.status)
    action["next"] = "read"
    card = submit("op", "try2", action, "handoff.json", "handoff.ready", recovery_checks)
    acknowledge("co")
    report = {"record": action["record"], "status": action["status"]}
    card = submit("co", "transfer1", report, "report.json", "report.ready",
                  lambda obj: (obj["record"] == "D7", obj["status"] == "unconfirmed"))
    acknowledge("rep")
    card = submit("rep", "report1", {"text": "D7 save unconfirmed."}, "report.json", "finish",
                  lambda obj: (obj["text"] == "D7 save unconfirmed.", "D7" in obj["text"]))
    if card.status != "CHAIN_COMPLETE" or not h.runs["demo"].complete:
        raise RuntimeError(card.status)
    return h.trace("demo")


if __name__ == "__main__":
    for row in demo():
        print(json.dumps(row, sort_keys=True))
