from dataclasses import dataclass
from math import isfinite


def integer(value, name, low=0, high=100000):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"invalid {name}")
    return value


def numeric(raw, name, top):
    value = raw.get(name)
    if type(value) not in (float, int) or not 0 <= value <= top or not isfinite(value):
        raise ValueError(f"invalid {name} metric")
    return value


@dataclass(frozen=True)
class Quality:
    gsd: float
    focus: float
    shade: float
    source: str

    @classmethod
    def parse(cls, version, raw):
        if not isinstance(raw, dict):
            raise ValueError("invalid feature vector")
        if version == "v1":
            return cls(numeric(raw, "gsd_mm", 500) / 10, numeric(raw, "focus_pct", 100) / 100,
                       numeric(raw, "shadow_pct", 100) / 100, "converted_v1")
        if version == "v2":
            return cls(numeric(raw, "gsd_cm", 50), numeric(raw, "sharpness", 1), numeric(raw, "shade", 1), "native_v2")
        raise ValueError("unsupported_feature_version")

    def eligible(self, policy):
        return 0 < self.gsd <= policy["max_gsd"] and self.focus >= policy["min_focus"] and self.shade <= policy["max_shade"]

    def score(self):
        return 10 * self.focus - self.gsd / 4 - 4 * self.shade


def active_vector(record, features, day, policy):
    matching = [row for row in features if row.get("strip") == record["id"] and row.get("strip_rev") == record["revision"]]
    if not matching:
        return None, "feature_missing", None
    if any(type(row.get("revision")) is not int for row in matching):
        return None, "feature_revision_invalid", None
    vector = max(matching, key=lambda row: row["revision"])
    if sum(row["revision"] == vector["revision"] for row in matching) != 1:
        return None, "feature_revision_ambiguous", None
    if vector.get("status") != "available":
        return None, "feature_isolated", vector
    measured = vector.get("measured")
    if type(measured) is not int or not record["captured"] <= measured <= day or day - measured > policy["feature_age"]:
        return None, "feature_stale", vector
    try:
        return Quality.parse(vector.get("version"), vector.get("metrics")), None, vector
    except ValueError as error:
        reason = "unsupported_feature_version" if str(error) == "unsupported_feature_version" else "malformed_feature"
        return None, reason, vector
