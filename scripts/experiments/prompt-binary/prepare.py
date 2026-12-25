"""Freeze an independent business oracle and deterministic control inputs."""
from copy import deepcopy
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "specs/005-prompt-binary-reproducibility/fixtures"


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")


def expected(amount, member, coupon):
    if amount <= 0:
        return 0
    if amount >= 100000:
        tier = 12000 if member else 4000
    elif member and amount >= 60000:
        tier = 6000
    else:
        tier = 0
    discount = 3000 if coupon and amount >= 75000 and (not member or amount >= 100000) else 0
    net = amount - tier - discount
    return net + (2500 if net < 55000 else 0)


def generate():
    FIXTURE.mkdir(parents=True, exist_ok=True)
    numbers = {-2**31, 2**31 - 1}
    numbers.update(t + delta for t in (0, 55000, 60000, 61000, 75000, 100000) for delta in (-1, 0, 1))
    cases = []
    for member, coupon, amount in itertools.product((False, True), (False, True), sorted(numbers)):
        cases.append(dict(caseId=f"case_{len(cases)+1:02}", function="order_total",
            arguments=[amount, member, coupon], expected={"value": expected(amount, member, coupon)}))
    assert len(cases) == 80
    write(FIXTURE / "cases.json", cases)

    signature = dict(id="order_total", name="OrderTotal", parameters=[
        dict(id="amount", type="i32"), dict(id="member", type="bool"), dict(id="coupon", type="bool")],
        returns="i32", effects=[])
    write(FIXTURE / "approved.json", dict(schemaVersion="0.1", moduleId="order_study",
        functions=[dict(signature, allowedFailures=["overflow"])]))

    ids = itertools.count(1)
    def node(op, **fields):
        return dict(id=f"n{next(ids)}", op=op, **fields)

    def number(value):
        return node("const", type="i32", value=value)

    def arg(parameter="amount"):
        return node("arg", parameter=parameter)

    def test(op, left, right):
        return node(op, left=left, right=right)

    def choose(condition, yes, no):
        return node("if", condition=condition, then=yes, **{"else": no})

    def below(threshold):
        return test("lt", arg(), number(threshold))

    def tier():
        return choose(arg("member"), choose(below(60000), number(0), choose(below(100000), number(6000), number(12000))),
                      choose(below(100000), number(0), number(4000)))

    def discount():
        return choose(arg("coupon"), choose(below(75000), number(0),
                      choose(arg("member"), choose(below(100000), number(0), number(3000)), number(3000))), number(0))

    def net():
        return test("sub", test("sub", arg(), tier()), discount())

    def total():
        return choose(test("lt", net(), number(55000)), test("add", net(), number(2500)), net())

    control = dict(schemaVersion="0.1", moduleId="order_study",
                   functions=[dict(signature, failures=["overflow"], body=choose(below(1), number(0), total()))])
    write(FIXTURE / "control.air.json", control)
    def sorted_reversed(obj):
        if isinstance(obj, dict):
            return {key: sorted_reversed(obj[key]) for key in reversed(obj)}
        if isinstance(obj, list):
            return [sorted_reversed(value) for value in obj]
        return obj

    expression = deepcopy(control)
    (FIXTURE / "space-order.air.json").write_text(json.dumps(sorted_reversed(expression), separators=(",", ":")),
                                                 encoding="utf8")
    reflection = deepcopy(control)
    body = reflection["functions"][0]["body"]
    condition = body["condition"]
    condition["op"] = "le"
    condition["left"], condition["right"] = condition["right"], condition["left"]
    body["then"], body["else"] = body["else"], body["then"]
    write(FIXTURE / "branch-reversal.air.json", reflection)

    changed = deepcopy(control)
    def shipping(obj):
        if isinstance(obj, dict):
            if obj.get("op") == "const" and obj.get("value") == 2500:
                obj["value"] = 2501
            for value in obj.values():
                shipping(value)
        elif isinstance(obj, list):
            for value in obj:
                shipping(value)
    shipping(changed)
    write(FIXTURE / "wrong-shipping.air.json", changed)


if __name__ == "__main__":
    generate()
