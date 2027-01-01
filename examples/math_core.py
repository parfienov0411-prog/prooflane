"""New synthetic examples for the standalone exact mathematics API."""
import json

from prooflane.math import evaluate, generate_linear, verify


def run():
    fraction = {"schema_version": 1, "operation": "fraction.add",
                "args": {"left": "1/3", "right": "1/6"}}
    proportion = {"schema_version": 1, "operation": "proportion.solve",
                  "args": {"a": "2/3", "b": "5", "d": "15"}, "unit": "m"}
    system = {"schema_version": 1, "operation": "linear.system2",
              "args": {"a11": 1, "a12": 1, "b1": 5, "a21": 1, "a22": -1, "b2": 1}}
    mean = {"schema_version": 1, "operation": "statistics.mean",
            "args": {"values": ["1/2", "1/4", "3/4"]}}
    generated = generate_linear(42)
    return {"fraction": evaluate(fraction), "equivalent_answer": verify(fraction, "2/4"),
            "proportion": evaluate(proportion), "system": evaluate(system),
            "mean": evaluate(mean), "generated": generated,
            "generated_solution": evaluate(generated)}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
