"""Synthetic headless lessons using the optional exact math module."""
import hashlib
import json
import tempfile
from pathlib import Path

from prooflane.lesson import LessonSession, compile_lesson
from prooflane.renderers.text import render


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def recipe(task_id, statement, operation, keys):
    return {"schema_version": 1, "id": task_id,
            "source": {"kind": "authored", "ref": task_id + "/synthetic",
                       "text": statement, "sha256": sha(statement.encode("utf-8"))},
            "operation": operation, "component_recipe": "number-lesson",
            "visual": {"renderer": "number-view", "objects": [
                {"id": key, "kind": "number", "value_ref": "args." + key} for key in keys]},
            "constraints": {"validation": "prooflane.math.verify.v1", "answer_domain": "exact_or_status"},
            "actions": [
                {"id": "inspect-first", "kind": "inspect", "prompt": "Inspect the first value.",
                 "reveal": keys[:1], "diagnostic": "Check the first value.", "hint": "Read its exact fraction."},
                {"id": "inspect-rest", "kind": "inspect", "prompt": "Inspect the remaining values.",
                 "reveal": keys[1:], "diagnostic": "Check the remaining values.", "hint": "Read each exact fraction."},
                {"id": "answer", "kind": "answer", "prompt": "Enter the exact result.",
                 "reveal": [], "diagnostic": "Recheck the relationship and try again.",
                 "hint": "Use exact arithmetic; equivalent fractions are accepted."}]}


def run():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "math.txt").write_bytes(b"portable math interface v1")
        (root / "view.txt").write_bytes(b"number renderer contract v1")
        catalog = {"schema_version": 1, "components": [
            {"id": "math-core", "pins": {"math.txt": sha((root / "math.txt").read_bytes())}},
            {"id": "number-view", "depends_on": ["math-core"],
             "pins": {"view.txt": sha((root / "view.txt").read_bytes())}}],
            "recipes": {"number-lesson": ["number-view"]}}
        tasks = [
            recipe("fraction-demo", "Add two exact fractions.",
                   {"schema_version": 1, "operation": "fraction.add", "args": {"left": "1/3", "right": "1/6"}},
                   ["left", "right"]),
            recipe("proportion-demo", "Solve a proportional relation.",
                   {"schema_version": 1, "operation": "proportion.solve", "args": {"a": 2, "b": 3, "d": 6}},
                   ["a", "b", "d"]),
            recipe("equation-demo", "Solve a linear relation.",
                   {"schema_version": 1, "operation": "linear.solve", "args": {"a": 2, "b": 3, "c": 8}},
                   ["a", "b", "c"]),
        ]
        answers = ["2/4", "4", "10/4"]
        output = []
        for task, answer in zip(tasks, answers):
            plan = compile_lesson(task, catalog, root)
            session = LessonSession(plan)
            initial = session.view()
            session.advance()
            session.advance()
            wrong = session.submit("0")
            session.undo()
            session.redo()
            finished = session.submit(answer)
            output.append({"task_id": plan["task_id"], "plan_sha": plan["plan_sha"],
                           "initial_visible_objects": len(initial["visual"]["objects"]),
                           "wrong_attempt_retained": len(wrong["attempts"]) == 1 and not wrong["done"],
                           "corrected": finished["done"] and len(finished["attempts"]) == 2,
                           "text_preview": render(finished),
                           "result": finished["result"]})
        return {"schema_version": 1, "lessons": output,
                "note": "Synthetic author-time plans and in-memory sessions; no application deployment."}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
