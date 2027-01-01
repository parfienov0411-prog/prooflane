"""Explicit, self-reported work cycles, never inferred from silence."""
from __future__ import annotations

from datetime import datetime, timezone

from .core import identifier, unique_ids


def timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Timestamp needed")
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Timestamp needs a UTC offset")
    return t.astimezone(timezone.utc)


def work_status(events: list[dict], now: str, stale_minutes: int = 20) -> dict:
    """Use event timestamps supplied by the caller (e.g. service creation time).

    Terminal events are immutable; orphan/out-of-order events do not open runs.
    Missing signals mean UNKNOWN, not idleness or proof of CPU utilisation.
    """
    cutoff = timestamp(now)
    if type(stale_minutes) is not int or stale_minutes <= 0:
        raise ValueError("Positive integer stale threshold required")
    if not isinstance(events, list):
        raise ValueError("Expected event list")
    valid, rejected = [], []
    for index, event in enumerate(events):
        try:
            if not isinstance(event, dict):
                raise ValueError("Expected event object")
            t = timestamp(event.get("at"))
            agent, run, task = (identifier(event.get(k)) for k in ("agent", "run_id", "task_id"))
            kind = event.get("event")
            if t > cutoff or kind not in ("START", "HEARTBEAT", "END"):
                raise ValueError("Future or invalid event")
            if kind == "END" and event.get("outcome") not in ("DONE", "BLOCKED", "PAUSED", "LIMIT", "NO_TASKS"):
                raise ValueError("Invalid end outcome")
            valid.append((t, index, agent, run, task, kind, event.get("outcome")))
        except (ValueError, TypeError, OverflowError):
            rejected.append(index)
    runs = {}
    for t, index, agent, run, task, kind, outcome in sorted(valid):
        key = agent, run
        old = runs.get(key)
        if kind == "START":
            if old is None:
                runs[key] = {"agent": agent, "run_id": run, "task_id": task,
                             "start": t, "last": t, "end": None, "outcome": None, "index": index}
            elif old["task_id"] != task:
                rejected.append(index)
            continue
        if old is None or old["task_id"] != task or old["end"] is not None:
            rejected.append(index)
            continue
        old["last"] = t
        if kind == "END":
            old.update(end=t, outcome=outcome)
    result = []
    for agent in sorted({r["agent"] for r in runs.values()}):
        belonging = [r for r in runs.values() if r["agent"] == agent]
        r = max(belonging, key=lambda x: (x["start"], x["index"]))
        age = int((cutoff - r["last"]).total_seconds())
        state = (r["outcome"] if r["end"] is not None else
                 "REPORTED_ACTIVE" if age < stale_minutes * 60 else "UNKNOWN_NO_SIGNAL")
        result.append({"agent": agent, "run_id": r["run_id"], "task_id": r["task_id"], "status": state,
                       "start": r["start"].isoformat(), "last_signal": r["last"].isoformat(),
                       "end": r["end"].isoformat() if r["end"] else None,
                       "seconds_since_signal": age,
                       "elapsed_wall_seconds": int((r["end"] - r["start"]).total_seconds()) if r["end"] else None,
                       "previous_open": sum(x is not r and x["end"] is None for x in belonging)})
    return {"agents": result, "rejected_event_indexes": sorted(rejected),
            "note": "Self-reported events. Elapsed wall time is not measured active compute time."}


def select_scope(plan: dict, inventory: dict) -> dict:
    """Partition an ID inventory into deterministic independent scope batches.

    Inventory completeness is explicit; missing IDs in incomplete groups remain
    unknown. IDs cannot silently be counted as new twice or claimed from HOLD.
    """
    if not isinstance(plan, dict) or not isinstance(inventory, dict):
        raise ValueError("Expected scope objects")
    groups, all_ids = {}, set()
    for name, ids in plan.items():
        name, ids = identifier(name), set(unique_ids(ids))
        if all_ids & ids:
            raise ValueError("Duplicate scope membership")
        all_ids |= ids
        groups[name] = ids
    complete = set(unique_ids(inventory.get("complete_groups", [])))
    if not complete <= set(groups):
        raise ValueError("Unknown group")
    states = {name: set(unique_ids(inventory.get(name, []))) for name in ("installed", "active", "hold")}
    if any(not ids <= all_ids for ids in states.values()):
        raise ValueError("Unknown inventory ID")
    if any(states[a] & states[b] for a, b in (("installed", "active"), ("installed", "hold"), ("active", "hold"))):
        raise ValueError("Contradictory inventory states")
    reserved = set.union(*states.values())
    out = []
    for name, ids in sorted(groups.items()):
        remaining = sorted(ids - reserved)
        out.append({"group": name, "count": len(ids),
                    **{k: sorted(ids & v) for k, v in states.items()},
                    "eligible": remaining if name in complete else [],
                    "unknown": [] if name in complete else remaining})
    return {"groups": out, "total_ids": len(all_ids), "eligible_count": sum(len(x["eligible"]) for x in out)}
