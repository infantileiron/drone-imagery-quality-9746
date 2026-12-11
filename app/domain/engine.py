from .quality import active_vector, integer


def evaluate(query, records, policy, context):
    if not {"site", "start_tree", "end_tree"} <= query.keys():
        return {"items": [], "status": "need_inventory_span"}
    if query["site"] not in policy["sites"]:
        raise ValueError("unknown tree inventory site")
    start = integer(query["start_tree"], "start tree", 1)
    end = integer(query["end_tree"], "end tree", start)
    day = integer(query.get("day", policy["day"]), "work day")
    review = query.get("allow_review", False)
    text = query.get("text", "")
    if type(review) is not bool or not isinstance(text, str) or len(text) > 180:
        raise ValueError("invalid imagery filter")
    words = set(text.casefold().split())
    features = [row for row in records if row.get("kind") == "feature"]
    choices, rejects = [], 0
    for row in records:
        if row.get("kind") != "strip" or row.get("state") != "active" or row.get("site") != query["site"]:
            continue
        try:
            floor = integer(row.get("first_tree"), "first strip tree", 1)
            ceiling = integer(row.get("last_tree"), "last strip tree", floor)
            captured = integer(row.get("captured"), "capture day")
            overlaps = max(0, min(end, ceiling) - max(start, floor) + 1) / (end - start + 1)
            if not 0 <= day - captured <= policy["clip_age"] or overlaps < policy["min_overlap"]:
                continue
            if words - set(row["title"].casefold().split()):
                continue
            value, reason, vector = active_vector(row, features, day, policy)
        except (ValueError, KeyError, AttributeError):
            rejects += 1
            continue
        verified = value is not None
        if verified and not value.eligible(policy):
            continue
        if not verified and not review:
            continue
        score = value.score() + 3 * overlaps if verified else overlaps
        receipt = {"id": row["id"], "span_coverage": round(overlaps, 5), "strip_revision": row["revision"],
                   "feature_revision": vector["revision"] if vector else None, "confidence": value.source if verified else "manual_only",
                   "review_reason": reason, "normalized": {"gsd_cm": value.gsd, "focus": value.focus, "shade": value.shade}
                   if verified else None}
        choices.append((not verified, -score, -captured, row["id"], receipt))
    return {"items": [row[-1] for row in sorted(choices)[:15]], "quarantined": rejects, "status": "complete" if choices else "no_usable_strip"}
