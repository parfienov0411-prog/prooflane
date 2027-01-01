"""Original, portable exact arithmetic operations with a versioned JSON interface.

No expression evaluation, course data, rendering, service access or approximate
floating-point answers. This optional module does not alter Prooflane's core.
"""
from __future__ import annotations

import hashlib
import re
from fractions import Fraction
from typing import Any


MAX_BITS = 256
MAX_VALUES = 1000
RATIONAL_TEXT = re.compile(r"[+-]?[0-9]+(?:/[0-9]+|\.[0-9]+)?\Z")
UNIT_TEXT = re.compile(r"[A-Za-z][A-Za-z0-9_./^-]{0,31}\Z")


class DomainError(ValueError):
    """Invalid operation, domain or exact numeric input."""


def _bounded(value: Fraction) -> Fraction:
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_BITS:
        raise DomainError("rational exceeds bit limit")
    return value


def rational(value: Any) -> Fraction:
    """Parse an exact rational; floats, booleans and expressions are forbidden."""
    try:
        if type(value) is int or isinstance(value, Fraction):
            result = Fraction(value)
        elif isinstance(value, str) and len(value) <= 80 and RATIONAL_TEXT.fullmatch(value):
            result = Fraction(value)
        elif isinstance(value, dict) and set(value) == {"numerator", "denominator"}:
            if type(value["numerator"]) is not int or type(value["denominator"]) is not int:
                raise DomainError("integer numerator and denominator required")
            result = Fraction(value["numerator"], value["denominator"])
        else:
            raise DomainError("exact rational required")
    except (ValueError, ZeroDivisionError) as exc:
        raise DomainError("invalid rational") from exc
    return _bounded(result)


def _unit(value: Any) -> str:
    if not isinstance(value, str) or (value != "1" and not UNIT_TEXT.fullmatch(value)):
        raise DomainError("invalid unit")
    return value


def _args(spec: dict, op: str, keys: set[str]) -> dict:
    if type(spec.get("schema_version")) is not int or spec.get("schema_version") != 1 or spec.get("operation") != op:
        raise DomainError("unsupported operation version")
    args = spec.get("args")
    if not isinstance(args, dict) or set(args) != keys:
        raise DomainError("invalid operation arguments")
    return args


def _value(value: Fraction, unit: str = "1") -> dict:
    return {"value": str(_bounded(value)), "unit": _unit(unit)}


def _result(op: str, status: str, value: Any) -> dict:
    return {"schema_version": 1, "operation": op, "status": status, "result": value}


def evaluate(spec: dict) -> dict:
    """Compute an exact public result from a trusted declarative operation spec."""
    if not isinstance(spec, dict) or set(spec) not in ({"schema_version", "operation", "args"},
                                                      {"schema_version", "operation", "args", "unit"},
                                                      {"schema_version", "operation", "args", "units"}):
        raise DomainError("invalid operation spec")
    if type(spec["schema_version"]) is not int or spec["schema_version"] != 1:
        raise DomainError("unsupported operation version")
    op = spec.get("operation")
    if op in ("fraction.add", "fraction.subtract", "fraction.multiply", "fraction.divide"):
        if "unit" in spec or "units" in spec:
            raise DomainError("fraction operation is dimensionless")
        a = _args(spec, op, {"left", "right"})
        left, right = rational(a["left"]), rational(a["right"])
        if op == "fraction.add": value = left + right
        elif op == "fraction.subtract": value = left - right
        elif op == "fraction.multiply": value = left * right
        else:
            if right == 0: raise DomainError("division by zero")
            value = left / right
        return _result(op, "VALUE", _value(value))
    if op == "quantity.add":
        if "unit" in spec or "units" in spec:
            raise DomainError("units belong to operands")
        a = _args(spec, op, {"left", "right"})
        left, right = a["left"], a["right"]
        if not isinstance(left, dict) or not isinstance(right, dict) or set(left) != {"value", "unit"} or set(right) != {"value", "unit"}:
            raise DomainError("quantities require value and unit")
        unit = _unit(left["unit"])
        if unit != _unit(right["unit"]):
            raise DomainError("unit mismatch")
        return _result(op, "VALUE", _value(rational(left["value"]) + rational(right["value"]), unit))
    if op == "proportion.solve":
        if "units" in spec: raise DomainError("unexpected units")
        unit = _unit(spec.get("unit", "1"))
        a = _args(spec, op, {"a", "b", "d"})
        left, denominator, right_denominator = (rational(a[k]) for k in ("a", "b", "d"))
        if denominator == 0 or right_denominator == 0:
            raise DomainError("proportion denominator is zero")
        return _result(op, "VALUE", _value(left * right_denominator / denominator, unit))
    if op == "linear.solve":
        if "units" in spec: raise DomainError("unexpected units")
        unit = _unit(spec.get("unit", "1"))
        a = _args(spec, op, {"a", "b", "c"})
        coefficient, offset, target = (rational(a[k]) for k in ("a", "b", "c"))
        if coefficient == 0:
            return _result(op, "INFINITE" if offset == target else "NONE", None)
        return _result(op, "UNIQUE", _value((target - offset) / coefficient, unit))
    if op == "linear.system2":
        if "unit" in spec: raise DomainError("unexpected unit")
        a = _args(spec, op, {"a11", "a12", "b1", "a21", "a22", "b2"})
        a11, a12, b1, a21, a22, b2 = (rational(a[k]) for k in ("a11", "a12", "b1", "a21", "a22", "b2"))
        units = spec.get("units", {"x": "1", "y": "1"})
        if not isinstance(units, dict) or set(units) != {"x", "y"}:
            raise DomainError("system units require x and y")
        units = {key: _unit(value) for key, value in units.items()}
        determinant = a11 * a22 - a12 * a21
        dx, dy = b1 * a22 - a12 * b2, a11 * b2 - b1 * a21
        if determinant == 0:
            zero_row_conflict = ((a11 == a12 == 0 and b1 != 0)
                                 or (a21 == a22 == 0 and b2 != 0))
            return _result(op, "INFINITE" if dx == dy == 0 and not zero_row_conflict else "NONE", None)
        return _result(op, "UNIQUE", {"x": _value(dx / determinant, units["x"]),
                                       "y": _value(dy / determinant, units["y"])})
    if op in ("statistics.mean", "statistics.median"):
        if "units" in spec: raise DomainError("unexpected units")
        unit = _unit(spec.get("unit", "1"))
        a = _args(spec, op, {"values"})
        values = a["values"]
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_VALUES:
            raise DomainError("statistics require 1 to 1000 values")
        xs = [rational(x) for x in values]
        if op == "statistics.mean": value = sum(xs, Fraction(0)) / len(xs)
        else:
            xs.sort()
            n = len(xs)
            value = xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
        return _result(op, "VALUE", _value(value, unit))
    raise DomainError("unknown operation")


def _answer_value(submitted: Any, expected: dict) -> bool:
    unit = expected["unit"]
    if unit != "1":
        if not isinstance(submitted, dict) or set(submitted) != {"value", "unit"} or submitted["unit"] != unit:
            return False
        submitted = submitted["value"]
    elif isinstance(submitted, dict) and set(submitted) == {"value", "unit"}:
        if submitted["unit"] != "1": return False
        submitted = submitted["value"]
    return rational(submitted) == rational(expected["value"])


def verify(spec: dict, submitted: Any) -> dict:
    """Check an alternative exact answer without exposing the expected result."""
    result = evaluate(spec)
    try:
        if result["status"] in ("NONE", "INFINITE"):
            correct = submitted == result["status"]
        elif result["operation"] == "linear.system2":
            correct = (isinstance(submitted, dict) and set(submitted) == {"x", "y"}
                       and all(_answer_value(submitted[k], result["result"][k]) for k in ("x", "y")))
        else:
            correct = _answer_value(submitted, result["result"])
    except DomainError:
        return {"correct": False, "reason": "INVALID_ANSWER"}
    return {"correct": bool(correct), "reason": "MATCH" if correct else "DIFFERENT_VALUE"}


def generate_linear(seed: int) -> dict:
    """Return a deterministic synthetic equation with a unique integer root."""
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise DomainError("seed must be a nonnegative 64-bit integer")
    raw = hashlib.sha256(f"prooflane-linear-v1:{seed}".encode("ascii")).digest()
    a = 1 + raw[0] % 9
    if raw[1] & 1: a = -a
    root = int(raw[2] % 21) - 10
    b = int(raw[3] % 21) - 10
    return {"schema_version": 1, "operation": "linear.solve",
            "args": {"a": a, "b": b, "c": a * root + b}}
