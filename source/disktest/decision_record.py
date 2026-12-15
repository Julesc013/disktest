"""Cross-check decision contents independently of filesystem publication."""
import re

from . import result_model, runtime_errors


def prepared_fields(record, roles):
    """The job closes before its own hash or final journal hashes can exist."""
    fields = {key: record[key] for key in (
        "schema", "job_id", "plan_sha256", "epoch", "facts_sha256", "result", "card", "post")}
    return dict(fields, journal_roles=list(roles))


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)


def verify(record):
    """Validate readers and the staged writer against the same result contract."""
    result, card, post = record.get("result"), record.get("card"), record.get("post")
    if (type(record.get("schema")) is not int or record["schema"] not in (1, 2)
            or not _digest(record.get("facts_sha256")) or not isinstance(result, dict)
            or not isinstance(card, dict) or not isinstance(post, dict)):
        raise runtime_errors.CheckError("Invalid decision fields")
    disposition = result.get("disposition")
    if (not isinstance(disposition, str) or disposition not in result_model.DISPOSITION_EXITS
            or type(result.get("exit_code")) is not int
            or result["exit_code"] != result_model.DISPOSITION_EXITS[disposition]
            or record["schema"] == 1 and disposition in ("diagnostics-complete", "blocked-requirements")
            or result.get("verdict") != result_model.public_verdict(disposition, record["schema"]).value
            or card.get("verdict") != result["verdict"]):
        raise runtime_errors.CheckError("Decision, display and exit status disagree")
    if disposition in ("pass", "pass-fast") and post.get("state") != "current":
        raise runtime_errors.CheckError("Acceptance lacks current final health")
    if post.get("state") == "current":
        source, material = post.get("source_sequence"), post.get("last_material_sequence")
        if (type(source) is not int or type(material) is not int or not source > material >= 0
                or not isinstance(post.get("health_source_id"), str) or not post["health_source_id"]
                or post.get("health_available") is not True or post.get("target_epoch") != record["epoch"]
                or post.get("plan_sha256") != record["plan_sha256"]):
            raise runtime_errors.CheckError("Decision claims stale or unbound health")
    journals = record.get("journals")
    if not isinstance(journals, list) or len(journals) not in (1, 2):
        raise runtime_errors.CheckError("Missing or duplicate decision receipts")
    roles = []
    for item, expected in zip(journals, ("internal-debug", "operator")):
        if (not isinstance(item, dict) or item.get("role") != expected
                or type(item.get("bytes")) is not int or item["bytes"] <= 0
                or type(item.get("sequence")) is not int or item["sequence"] <= 0
                or not _digest(item.get("sha256"))):
            raise runtime_errors.CheckError("Invalid journal closing receipt")
        roles.append(expected)
    return roles


def check_target(post, original, observed):
    """A replacement can explain a refusal but can never supply health."""
    if post.get("target_epoch") != original or not original or (
            observed != original and (post.get("state") != "prohibited" or "health_source_id" in post)):
        raise runtime_errors.CheckError("Final health crosses a target change")


def match_health(post, final, proof, observations, original):
    """Reconcile the last final event with the accepted stage and its command."""
    if not post and final is None:
        return
    if final is None:
        raise runtime_errors.CheckError("Decision lacks a retained final observation")
    observed = final.get("observed_epoch", final.get("target_epoch"))
    check_target(post, original, observed)
    fields = {key: value for key, value in final.items()
              if key not in ("event_id", "time_utc", "monotonic_seconds", "observed_epoch")}
    if post != fields:
        raise runtime_errors.CheckError("Decision differs from the retained final observation")
    if post.get("state") != "current":
        return
    source = post["health_source_id"]
    if (not proof or source not in proof.get("source_observation_ids", ())
            or observations.get(source, (None, None))[1] != post["target_epoch"]
            or proof.get("target_epoch") != post["target_epoch"]
            or dict(proof.get("details", {}), state="current", target_epoch=proof["target_epoch"]) != post):
        raise runtime_errors.CheckError("Final observation lacks matching stage and command evidence")
