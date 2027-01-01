import copy
import io
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout

from examples.lesson_compiler import recipe, run, sha
from prooflane.lesson import LessonError, LessonSession, compile_lesson
from prooflane.lesson_cli import main
from prooflane.renderers.text import render


def fixture(root):
    (root / "math.txt").write_bytes(b"math-v1")
    (root / "view.txt").write_bytes(b"view-v1")
    catalog = {"schema_version": 1, "components": [
        {"id": "math-core", "pins": {"math.txt": sha(b"math-v1")}},
        {"id": "number-view", "depends_on": ["math-core"], "pins": {"view.txt": sha(b"view-v1")}}],
        "recipes": {"number-lesson": ["number-view"]}}
    task = recipe("fraction-demo", "Add two exact fractions.",
                  {"schema_version": 1, "operation": "fraction.add", "args": {"left": "1/3", "right": "1/6"}},
                  ["left", "right"])
    return catalog, task


class CompilerTests(unittest.TestCase):
    def test_deterministic_plan_and_no_preanswer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog, task = fixture(root)
            a, b = compile_lesson(task, catalog, root), compile_lesson(task, catalog, root)
            self.assertEqual(a["plan_sha"], b["plan_sha"])
            session = LessonSession(a)
            first = session.view()
            self.assertEqual(first["visual"]["objects"], [])
            self.assertIsNone(first["result"])
            self.assertNotIn("1/2", render(first))
            session.advance()
            self.assertEqual([x["id"] for x in session.view()["visual"]["objects"]], ["left"])
            session.advance()
            wrong = session.submit("0")
            self.assertFalse(wrong["done"])
            self.assertEqual(wrong["attempts"][0]["answer"], "0")
            self.assertTrue(wrong["hint"])
            self.assertIsNone(wrong["result"])
            session.undo()
            self.assertEqual(session.view()["attempts"], [])
            session.redo()
            self.assertEqual(len(session.view()["attempts"]), 1)
            done = session.submit("2/4")
            self.assertTrue(done["done"])
            self.assertEqual(done["result"]["result"]["value"], "1/2")
            self.assertEqual(len(done["attempts"]), 2)
            with self.assertRaises(LessonError): session.submit("1/2")

    def test_source_pins_renderer_and_semantic_change(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog, task = fixture(root)
            initial = compile_lesson(task, catalog, root)
            changed = copy.deepcopy(task)
            changed["operation"]["args"]["right"] = "1/4"
            new = compile_lesson(changed, catalog, root)
            self.assertEqual(initial["task_id"], new["task_id"])
            self.assertNotEqual(initial["plan_sha"], new["plan_sha"])
            (root / "view.txt").write_bytes(b"view-v2")
            with self.assertRaises(LessonError): compile_lesson(task, catalog, root)
            catalog["components"][1]["pins"]["view.txt"] = sha(b"view-v2")
            presentation = compile_lesson(task, catalog, root)
            self.assertEqual(initial["task_id"], presentation["task_id"])
            self.assertNotEqual(initial["plan_sha"], presentation["plan_sha"])

    def test_invalid_recipe_and_missing_component(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog, task = fixture(root)
            changed = copy.deepcopy(task)
            changed["source"]["text"] = "Altered statement."
            with self.assertRaises(LessonError): compile_lesson(changed, catalog, root)
            changed = copy.deepcopy(task)
            changed["visual"]["objects"][0]["value_ref"] = "args.missing"
            with self.assertRaises(LessonError): compile_lesson(changed, catalog, root)
            changed = copy.deepcopy(task)
            changed["actions"][0]["kind"] = "answer"
            with self.assertRaises(LessonError): compile_lesson(changed, catalog, root)
            changed = copy.deepcopy(task)
            changed["visual"]["renderer"] = "unknown-renderer"
            with self.assertRaises(LessonError): compile_lesson(changed, catalog, root)
            catalog["recipes"]["number-lesson"] = ["missing"]
            with self.assertRaises(ValueError): compile_lesson(task, catalog, root)

    def test_public_example(self):
        result = run()
        self.assertEqual(len(result["lessons"]), 3)
        self.assertTrue(all(x["corrected"] and x["wrong_attempt_retained"] for x in result["lessons"]))

    def test_cli_compiles_author_json(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog, task = fixture(root)
            (root / "recipe.json").write_text(json.dumps(task), encoding="utf-8")
            (root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main([str(root / "recipe.json"), str(root / "catalog.json"), "--root", str(root)]), 0)
            self.assertEqual(json.loads(output.getvalue())["task_id"], task["id"])


try:
    import jsonschema
    from referencing import Registry, Resource
except ImportError:
    jsonschema = None


@unittest.skipIf(jsonschema is None, "Install optional jsonschema to test published schema")
class LessonSchemaTests(unittest.TestCase):
    def test_recipe_schema(self):
        root = Path(__file__).resolve().parents[1] / "schemas"
        math_schema = json.loads((root / "math-operation-v1.schema.json").read_text(encoding="utf-8"))
        lesson_schema = json.loads((root / "lesson-recipe-v1.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(lesson_schema)
        registry = Registry().with_resource(math_schema["$id"], Resource.from_contents(math_schema))
        validator = jsonschema.Draft202012Validator(lesson_schema, registry=registry)
        with tempfile.TemporaryDirectory() as temporary:
            _, task = fixture(Path(temporary))
            validator.validate(task)
            bad = copy.deepcopy(task)
            bad["actions"][0]["kind"] = "unknown"
            with self.assertRaises(jsonschema.ValidationError): validator.validate(bad)


if __name__ == "__main__":
    unittest.main()
