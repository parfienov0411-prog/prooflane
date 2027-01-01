import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from fractions import Fraction
from pathlib import Path

from examples.math_core import run
from prooflane.math import DomainError, evaluate, generate_linear, rational, verify
from prooflane.math.__main__ import main


def spec(operation, args, **extra):
    return {"schema_version": 1, "operation": operation, "args": args, **extra}


class RationalTests(unittest.TestCase):
    def test_exact_parsing_and_no_float(self):
        self.assertEqual(rational("0.1"), Fraction(1, 10))
        self.assertEqual(rational({"numerator": 2, "denominator": 4}), Fraction(1, 2))
        for value in (0.1, True, "1+1", "1/0", {"numerator": 1, "denominator": 0}, 2**300):
            with self.subTest(value=value), self.assertRaises(DomainError): rational(value)

    def test_fraction_operations_and_alternative_answer(self):
        cases = [("fraction.add", "1/2", "1/3", "5/6"),
                 ("fraction.subtract", "1/2", "1/3", "1/6"),
                 ("fraction.multiply", "1/2", "1/3", "1/6"),
                 ("fraction.divide", "1/2", "1/3", "3/2")]
        for operation, left, right, expected in cases:
            with self.subTest(operation=operation):
                task = spec(operation, {"left": left, "right": right})
                self.assertEqual(evaluate(task)["result"]["value"], expected)
                self.assertTrue(verify(task, {"numerator": Fraction(expected).numerator * 2,
                                               "denominator": Fraction(expected).denominator * 2})["correct"])
                self.assertFalse(verify(task, "0")["correct"])
        with self.assertRaises(DomainError):
            evaluate(spec("fraction.divide", {"left": 1, "right": 0}))

    def test_units_and_proportion(self):
        q = spec("quantity.add", {"left": {"value": "1/2", "unit": "m"},
                                  "right": {"value": "1/4", "unit": "m"}})
        self.assertEqual(evaluate(q)["result"], {"value": "3/4", "unit": "m"})
        self.assertTrue(verify(q, {"value": "6/8", "unit": "m"})["correct"])
        self.assertFalse(verify(q, "3/4")["correct"])
        q["args"]["right"]["unit"] = "s"
        with self.assertRaises(DomainError): evaluate(q)
        p = spec("proportion.solve", {"a": "2/3", "b": 5, "d": 15}, unit="m")
        self.assertEqual(evaluate(p)["result"], {"value": "2", "unit": "m"})
        self.assertTrue(verify(p, {"value": "4/2", "unit": "m"})["correct"])
        with self.assertRaises(DomainError): evaluate(spec("proportion.solve", {"a": 1, "b": 0, "d": 5}))


class EquationTests(unittest.TestCase):
    def test_linear_unique_none_infinite(self):
        unique = spec("linear.solve", {"a": 2, "b": 3, "c": 8})
        self.assertEqual(evaluate(unique)["result"]["value"], "5/2")
        self.assertTrue(verify(unique, "10/4")["correct"])
        self.assertEqual(evaluate(spec("linear.solve", {"a": 0, "b": 3, "c": 4}))["status"], "NONE")
        infinite = spec("linear.solve", {"a": 0, "b": 3, "c": 3})
        self.assertEqual(evaluate(infinite)["status"], "INFINITE")
        self.assertTrue(verify(infinite, "INFINITE")["correct"])
        with self.assertRaises(DomainError):
            evaluate(spec("linear.solve", {"a": 0, "b": 3, "c": 3}, unit="bad unit"))

    def test_system_unique_singular_and_zero_rows(self):
        unique = spec("linear.system2", {"a11": 1, "a12": 1, "b1": 5,
                                          "a21": 1, "a22": -1, "b2": 1})
        self.assertEqual(evaluate(unique)["result"], {"x": {"value": "3", "unit": "1"},
                                                     "y": {"value": "2", "unit": "1"}})
        self.assertTrue(verify(unique, {"x": "6/2", "y": 2})["correct"])
        self.assertFalse(verify(unique, {"x": 3, "y": 3})["correct"])
        self.assertEqual(evaluate(spec("linear.system2", {"a11": 1, "a12": 1, "b1": 2,
                                                         "a21": 2, "a22": 2, "b2": 4}))["status"], "INFINITE")
        self.assertEqual(evaluate(spec("linear.system2", {"a11": 0, "a12": 0, "b1": 1,
                                                         "a21": 0, "a22": 0, "b2": 0}))["status"], "NONE")

    def test_generated_equations_are_deterministic_and_correct(self):
        self.assertEqual(generate_linear(42), generate_linear(42))
        with self.assertRaises(DomainError): generate_linear(-1)
        for seed in range(100):
            task = generate_linear(seed)
            answer = rational(evaluate(task)["result"]["value"])
            a = task["args"]
            self.assertEqual(a["a"] * answer + a["b"], a["c"])
            self.assertTrue(verify(task, str(answer))["correct"])
        for a11, a12, a21, a22 in ((1, 2, 3, 5), (2, -1, 1, 4), (0, 3, 2, 0), (5, 0, 0, -2)):
            x, y = Fraction(2, 3), Fraction(-5, 4)
            b1, b2 = a11 * x + a12 * y, a21 * x + a22 * y
            task = spec("linear.system2", {"a11": a11, "a12": a12, "b1": str(b1),
                                           "a21": a21, "a22": a22, "b2": str(b2)})
            solution = evaluate(task)["result"]
            self.assertEqual((rational(solution["x"]["value"]), rational(solution["y"]["value"])), (x, y))


class StatisticsTests(unittest.TestCase):
    def test_exact_statistics_and_empty_domain(self):
        mean = spec("statistics.mean", {"values": ["1/2", "1/4", "3/4"]})
        self.assertEqual(evaluate(mean)["result"]["value"], "1/2")
        median = spec("statistics.median", {"values": [1, 4, 2, 3]})
        self.assertEqual(evaluate(median)["result"]["value"], "5/2")
        with self.assertRaises(DomainError): evaluate(spec("statistics.mean", {"values": []}))
        with self.assertRaises(DomainError): evaluate(spec("statistics.mean", {"values": [1.0]}))

    def test_public_example_and_cli(self):
        result = run()
        self.assertEqual(result["fraction"]["result"]["value"], "1/2")
        self.assertTrue(result["equivalent_answer"]["correct"])
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "task.json"
            path.write_text(json.dumps(spec("fraction.add", {"left": "1/3", "right": "1/6"})), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output): self.assertEqual(main(["solve", str(path)]), 0)
            self.assertEqual(json.loads(output.getvalue())["result"]["value"], "1/2")


try:
    import jsonschema
except ImportError:
    jsonschema = None


@unittest.skipIf(jsonschema is None, "Install optional jsonschema to test published schema")
class MathSchemaTests(unittest.TestCase):
    def test_operation_schema(self):
        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas/math-operation-v1.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)
        for value in (spec("fraction.add", {"left": "1/2", "right": "0.25"}),
                      spec("linear.solve", {"a": 2, "b": 3, "c": 8}), generate_linear(42)):
            validator.validate(value)
        for value in (spec("fraction.add", {"left": 1}),
                      spec("fraction.add", {"left": "1+1", "right": 2}),
                      spec("linear.solve", {"a": 1, "b": 2, "c": 3}, units={"x": "m", "y": "m"})):
            with self.assertRaises(jsonschema.ValidationError): validator.validate(value)


if __name__ == "__main__":
    unittest.main()
