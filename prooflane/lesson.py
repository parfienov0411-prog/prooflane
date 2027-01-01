"""Standalone author-time lesson compiler and in-memory interaction contract.

Plans separate public presentation from private validation. No storage, UI,
course content, authentication, deployment or release authority is included.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from .core import Catalog, canonical_sha, identifier
from .math import evaluate, rational, verify


class LessonError(ValueError):
    """Invalid authored recipe or attempted transition."""


def _text(value: Any, label: str, limit: int = 500) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise LessonError("invalid " + label)
    return value


def _recipe(value: Any) -> dict:
    if not isinstance(value, dict) or set(value) != {"schema_version", "id", "source", "operation",
                                                "component_recipe", "visual", "actions", "constraints"}:
        raise LessonError("invalid lesson recipe")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise LessonError("unsupported lesson recipe version")
    identifier(value["id"])
    identifier(value["component_recipe"])
    source = value["source"]
    if not isinstance(source, dict) or set(source) != {"kind", "ref", "text", "sha256"} or source["kind"] != "authored":
        raise LessonError("invalid source declaration")
    identifier(source["ref"])
    _text(source["text"], "source text", 2000)
    if hashlib.sha256(source["text"].encode("utf-8")).hexdigest() != source["sha256"]:
        raise LessonError("source bytes changed")
    constraints = value["constraints"]
    if constraints != {"validation": "prooflane.math.verify.v1", "answer_domain": "exact_or_status"}:
        raise LessonError("unsupported validation contract")
    visual = value["visual"]
    if not isinstance(visual, dict) or set(visual) != {"renderer", "objects"}:
        raise LessonError("invalid visual contract")
    identifier(visual["renderer"])
    objects = visual["objects"]
    if not isinstance(objects, list) or not objects:
        raise LessonError("visual objects required")
    seen = set()
    args = value["operation"].get("args") if isinstance(value["operation"], dict) else None
    if not isinstance(args, dict):
        raise LessonError("operation arguments required")
    for obj in objects:
        if not isinstance(obj, dict) or set(obj) != {"id", "kind", "value_ref"} or obj["kind"] != "number":
            raise LessonError("unsupported visual object")
        oid = identifier(obj["id"])
        ref = obj["value_ref"]
        if oid in seen or not isinstance(ref, str) or not ref.startswith("args.") or ref[5:] not in args:
            raise LessonError("invalid visual reference")
        rational(args[ref[5:]])
        seen.add(oid)
    actions = value["actions"]
    if not isinstance(actions, list) or len(actions) < 2:
        raise LessonError("inspect and answer actions required")
    action_ids = set()
    for index, action in enumerate(actions):
        if not isinstance(action, dict) or set(action) != {"id", "kind", "prompt", "reveal", "diagnostic", "hint"}:
            raise LessonError("invalid action")
        aid = identifier(action["id"])
        if aid in action_ids:
            raise LessonError("duplicate action")
        action_ids.add(aid)
        expected_kind = "answer" if index == len(actions) - 1 else "inspect"
        if action["kind"] != expected_kind:
            raise LessonError("answer must be final")
        _text(action["prompt"], "prompt")
        _text(action["diagnostic"], "diagnostic")
        _text(action["hint"], "hint")
        reveal = action["reveal"]
        if (not isinstance(reveal, list) or any(not isinstance(item, str) for item in reveal)
                or len(reveal) != len(set(reveal)) or not set(reveal) <= seen):
            raise LessonError("invalid reveal targets")
        if expected_kind == "answer" and reveal:
            raise LessonError("answer result is revealed by validation")
    return value


def compile_lesson(recipe: dict, catalog: dict, root: Path) -> dict:
    """Pin declared components and compile one deterministic portable plan."""
    recipe = _recipe(copy.deepcopy(recipe))
    result = evaluate(recipe["operation"])
    compiled = Catalog(catalog).compile([{"id": recipe["id"], "recipe": recipe["component_recipe"]}], root)
    group = compiled["groups"][0]
    if group["pin_status"] != "MATCH":
        raise LessonError("component pins are stale or absent")
    if recipe["visual"]["renderer"] not in group["components"]:
        raise LessonError("renderer is outside the component closure")
    objects = [{"id": obj["id"], "kind": "number", "value": str(rational(recipe["operation"]["args"][obj["value_ref"][5:]]))}
               for obj in recipe["visual"]["objects"]]
    public = {"statement": recipe["source"]["text"], "visual": {"renderer": recipe["visual"]["renderer"],
             "objects": objects}, "actions": [{"id": a["id"], "kind": a["kind"], "prompt": a["prompt"]}
                                           for a in recipe["actions"]]}
    plan_sha = canonical_sha({"recipe": recipe, "bundle": group["bundle_sha"]})
    return {"schema_version": 1, "task_id": recipe["id"], "plan_sha": plan_sha,
            "bundle_sha": group["bundle_sha"], "components": group["components"],
            "source": {"ref": recipe["source"]["ref"], "sha256": recipe["source"]["sha256"]},
            "public": public,
            "private": {"operation": recipe["operation"], "expected": result,
                        "actions": recipe["actions"]}}


class LessonSession:
    """In-memory inspect/answer/retry/undo/redo protocol for one compiled plan."""

    def __init__(self, plan: dict):
        if not isinstance(plan, dict) or plan.get("schema_version") != 1 or "private" not in plan:
            raise LessonError("compiled plan required")
        self.plan = copy.deepcopy(plan)
        self.events: list[dict] = []
        self.undone: list[dict] = []

    def _state(self) -> dict:
        step, attempts, revealed, done = 0, [], set(), False
        actions = self.plan["private"]["actions"]
        for event in self.events:
            if event["kind"] == "advance":
                revealed.update(actions[step]["reveal"])
                step += 1
            else:
                verdict = verify(self.plan["private"]["operation"], event["answer"])
                attempts.append({"answer": copy.deepcopy(event["answer"]), **verdict})
                done = verdict["correct"]
        return {"step": step, "attempts": attempts, "revealed": revealed, "done": done}

    def view(self) -> dict:
        state = self._state()
        actions = self.plan["private"]["actions"]
        action = actions[state["step"]]
        last = state["attempts"][-1] if state["attempts"] else None
        visible = [obj for obj in self.plan["public"]["visual"]["objects"] if obj["id"] in state["revealed"]]
        return {"task_id": self.plan["task_id"], "plan_sha": self.plan["plan_sha"],
                "statement": self.plan["public"]["statement"],
                "visual": {"renderer": self.plan["public"]["visual"]["renderer"], "objects": visible},
                "action": None if state["done"] else self.plan["public"]["actions"][state["step"]],
                "attempts": state["attempts"], "done": state["done"],
                "feedback": None if not last else ("MATCH" if last["correct"] else action["diagnostic"]),
                "hint": action["hint"] if last and not last["correct"] else None,
                "result": self.plan["private"]["expected"] if state["done"] else None,
                "can_undo": bool(self.events), "can_redo": bool(self.undone)}

    def advance(self) -> dict:
        state = self._state()
        if state["done"] or self.plan["private"]["actions"][state["step"]]["kind"] != "inspect":
            raise LessonError("inspect action required")
        self.events.append({"kind": "advance"})
        self.undone.clear()
        return self.view()

    def submit(self, answer: Any) -> dict:
        state = self._state()
        if state["done"] or self.plan["private"]["actions"][state["step"]]["kind"] != "answer":
            raise LessonError("answer action required")
        try:
            json.dumps(answer, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise LessonError("JSON answer required") from exc
        self.events.append({"kind": "submit", "answer": copy.deepcopy(answer)})
        self.undone.clear()
        return self.view()

    def undo(self) -> dict:
        if not self.events:
            raise LessonError("nothing to undo")
        self.undone.append(self.events.pop())
        return self.view()

    def redo(self) -> dict:
        if not self.undone:
            raise LessonError("nothing to redo")
        self.events.append(self.undone.pop())
        return self.view()
