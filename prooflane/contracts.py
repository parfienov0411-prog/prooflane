"""Deterministic one-dimensional numeric boundary cases from explicit contracts."""
from __future__ import annotations

import re
from fractions import Fraction

from .core import canonical_sha, digest, identifier
from .evidence import normalize_identity, plan_fixtures


def _fraction(value: str) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(r"-?\d+(?:/\d+)?", value):
        raise ValueError("Expected exact rational string")
    try:
        return Fraction(value)
    except ZeroDivisionError as exc:
        raise ValueError("Zero denominator in contract") from exc


def _format(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def _bounds(spec: dict) -> tuple:
    if not isinstance(spec, dict) or set(spec) - {"type", "min", "max", "min_inclusive", "max_inclusive", "exclude", "unit"}:
        raise ValueError("Invalid field contract")
    kind = spec.get("type")
    if kind not in ("integer", "rational"):
        raise ValueError("Unsupported field type")
    low = _fraction(spec["min"]) if "min" in spec else None
    high = _fraction(spec["max"]) if "max" in spec else None
    li, hi = spec.get("min_inclusive", True), spec.get("max_inclusive", True)
    if not isinstance(li, bool) or not isinstance(hi, bool):
        raise ValueError("Invalid inclusivity")
    if (low is None and "min_inclusive" in spec) or (high is None and "max_inclusive" in spec):
        raise ValueError("Inclusivity requires endpoint")
    if low is not None and high is not None and low > high:
        raise ValueError("Reversed interval")
    excluded = spec.get("exclude", [])
    if not isinstance(excluded, list):
        raise ValueError("Invalid exclusions")
    excluded = [_fraction(v) for v in excluded]
    if len(set(excluded)) != len(excluded):
        raise ValueError("Duplicate exclusion")
    excluded.sort()
    if kind == "integer" and any(v.denominator != 1 for v in excluded):
        raise ValueError("Fractional exclusion for integer field")
    unit = spec.get("unit")
    if unit is not None:
        identifier(unit)
    return kind, low, high, li, hi, excluded, unit


def _valid(value: Fraction, bounds: tuple) -> bool:
    kind, low, high, li, hi, excluded, _ = bounds
    return (not (kind == "integer" and value.denominator != 1)
            and not (low is not None and (value < low or (value == low and not li)))
            and not (high is not None and (value > high or (value == high and not hi)))
            and value not in excluded)


def _empty(bounds: tuple) -> bool:
    kind, low, high, li, hi, excluded, _ = bounds
    if low is not None and high is not None and low == high:
        return not (li and hi and _valid(low, bounds))
    if kind == "rational" or low is None or high is None:
        return False
    # ceil(low) and floor(high), then account for open endpoints.
    start = -(-low.numerator // low.denominator)
    end = high.numerator // high.denominator
    if not li and Fraction(start) == low: start += 1
    if not hi and Fraction(end) == high: end -= 1
    if start > end:
        return True
    return end - start + 1 <= sum(start <= x <= end for x in excluded)


def generate_boundaries(contract: dict) -> dict:
    """Produce example values; an independent oracle must judge system behavior."""
    if not isinstance(contract, dict) or set(contract) != {"schema_version", "id", "fields"} or contract["schema_version"] != 1:
        raise ValueError("Invalid contract v1")
    cid = identifier(contract["id"])
    fields = contract["fields"]
    if not isinstance(fields, dict) or not fields:
        raise ValueError("Contract requires fields")
    cases = []
    normalized = {}
    for field in sorted(fields):
        identifier(field)
        bounds = _bounds(fields[field])
        kind, low, high, li, hi, excluded, unit = bounds
        normalized[field] = {"type": kind, "min": _format(low) if low is not None else None,
                             "max": _format(high) if high is not None else None,
                             "min_inclusive": li, "max_inclusive": hi,
                             "exclude": [_format(x) for x in excluded], "unit": unit}
        candidates = [Fraction(0), Fraction(1), Fraction(-1), *excluded]
        if low is not None: candidates += [low - 1, low, low + 1]
        if high is not None: candidates += [high - 1, high, high + 1]
        if low is not None and high is not None: candidates.append((low + high) / 2)
        if kind == "integer":
            candidates.append(Fraction(1, 2))
            if low is not None: candidates += [Fraction(-(-low.numerator // low.denominator)), Fraction(low.numerator // low.denominator)]
            if high is not None: candidates += [Fraction(-(-high.numerator // high.denominator)), Fraction(high.numerator // high.denominator)]
        else:
            if low is not None and high is not None and low < high:
                candidates += [(low * 3 + high) / 4, (low + high * 3) / 4]
            elif low is not None: candidates.append(low + Fraction(1, 2))
            elif high is not None: candidates.append(high - Fraction(1, 2))
        if kind == "integer" and not _empty(bounds) and not any(_valid(x, bounds) for x in candidates):
            # At most len(excluded)+1 consecutive integers are needed to pass finite exclusions.
            seed = -(-low.numerator // low.denominator) if low is not None else 0
            if low is not None and not li and Fraction(seed) == low: seed += 1
            for n in range(seed, seed + len(excluded) + 1):
                if _valid(Fraction(n), bounds): candidates.append(Fraction(n)); break
        if kind == "rational" and not _empty(bounds) and not any(_valid(x, bounds) for x in candidates):
            for n in range(2, len(excluded) + 4):
                value = (low * (n - 1) + high) / n if low is not None and high is not None else (
                    low + Fraction(1, n) if low is not None else
                    high - Fraction(1, n) if high is not None else Fraction(1, n))
                if _valid(value, bounds): candidates.append(value); break
        seen = set()
        for value in candidates:
            if value in seen: continue
            seen.add(value)
            value_text = _format(value)
            cases.append({"id": f"{cid}/{field}/{len(seen)}", "field": field, "value": value_text,
                          "input_sha": canonical_sha({"field": field, "value": value_text, "unit": unit}),
                          "unit": unit, "expected": "VALID" if _valid(value, bounds) else "INVALID"})
        cases.append({"id": f"{cid}/{field}/zero-denominator", "field": field,
                      "value": "1/0", "input_sha": canonical_sha({"field": field, "value": "1/0", "unit": unit}),
                      "unit": unit, "expected": "INVALID"})
    fingerprint = canonical_sha({"schema_version": 1, "id": cid, "fields": normalized})
    return {"contract_sha": fingerprint, "cases": cases,
            "empty_fields": [field for field in sorted(fields) if _empty(_bounds(fields[field]))],
            "note": "One-dimensional projections only. Cases need a separate system oracle; no mathematical completeness claim."}


def plan_boundary_fixtures(generated: dict, identity_template: dict) -> dict:
    """Give every generated case its own complete evidence and fixture identity."""
    base = normalize_identity(identity_template)
    if not isinstance(generated, dict) or set(generated) != {"contract_sha", "cases", "empty_fields", "note"}:
        raise ValueError("Invalid generated boundary set")
    cases = generated["cases"]
    if not isinstance(cases, list):
        raise ValueError("Invalid cases")
    digest(generated["contract_sha"])
    jobs = []
    for case in cases:
        jid = identifier(case["id"])
        digest(case["input_sha"])
        if case["input_sha"] != canonical_sha({"field": case["field"], "value": case["value"], "unit": case["unit"]}):
            raise ValueError("Case input fingerprint mismatch")
        fixture_sha = canonical_sha({"contract_sha": generated["contract_sha"], "input_sha": case["input_sha"]})
        jobs.append({"id": jid, "identity": {**base, "scope_ids": [jid], "fixture_sha": fixture_sha}})
    return {"jobs": jobs, "plan": plan_fixtures(jobs),
            "note": "Separate case identities; no automatic test suppression or shared startup assumption."}
