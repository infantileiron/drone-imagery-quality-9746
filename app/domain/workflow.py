from .quality import Quality, integer


def apply(command, payload, records, policy, context):
    if command not in {"isolate_quality_vector", "restore_quality_vector"} or context["role"] != "publisher":
        raise ValueError("quality publisher required")
    row = next((record for record in records if record["id"] == payload.get("id") and record.get("kind") == "feature"), None)
    if row is None or integer(payload.get("revision"), "feature revision", 1) != row["revision"]:
        raise ValueError("stale quality vector")
    strip = next((record for record in records if record["id"] == row["strip"] and record.get("kind") == "strip"), None)
    if not strip or strip["revision"] != row["strip_rev"]:
        raise ValueError("source strip version changed")
    reason = payload.get("reason")
    if not isinstance(reason, str) or not 8 <= len(reason.strip()) <= 200:
        raise ValueError("a QA receipt note is required")
    updated = {**row, "revision": row["revision"] + 1, "quality_note": reason.strip(), "generation": context["generation"] + 1}
    if command == "isolate_quality_vector":
        if row.get("status") != "available":
            raise ValueError("quality already isolated")
        updated["status"] = "isolated"
    else:
        if row.get("status") != "isolated":
            raise ValueError("isolate the vector before replacing readings")
        measured = integer(payload.get("measured"), "measurement day", max(row["measured"], strip["captured"]), policy["day"])
        parsed = Quality.parse(payload.get("version"), payload.get("metrics"))
        if not parsed.eligible(policy):
            raise ValueError("replacement imagery quality does not meet the release rail")
        updated.update(status="available", measured=measured, version=payload["version"], metrics=payload["metrics"])
    return {"changes": [updated], "response": {"id": row["id"], "revision": updated["revision"], "status": updated["status"]}}
