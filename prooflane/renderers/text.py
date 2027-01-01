"""Minimal text adapter; consumes only LessonSession.view() public state."""


def render(view: dict) -> str:
    lines = [view["statement"]]
    for obj in view["visual"]["objects"]:
        lines.append(f"{obj['id']}: {obj['value']}")
    if view["action"] is not None:
        lines.append(view["action"]["prompt"])
    if view["feedback"]:
        lines.append(str(view["feedback"]))
    if view["hint"]:
        lines.append(str(view["hint"]))
    if view["done"]:
        lines.append("Result: " + str(view["result"]["result"]))
    return "\n".join(lines)
