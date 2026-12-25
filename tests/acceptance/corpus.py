"""Feature 001 draft corpus. Expectations come from Python integers and booleans."""

import copy
import hashlib
import itertools
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEEDS = ROOT / "specs/001-air-core/fixtures"
LOW, HIGH = -(2**31), 2**31 - 1
CORPUS_SEED = 20261225
INT, BOOL = "i32", "bool"
X, Y, FLAG = ("arg", "x"), ("arg", "y"), ("arg", "flag")


def checked(value):
    if not LOW <= value <= HIGH:
        raise OverflowError
    return value


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fn(key, name, params, returns, overflow, expression, oracle, requirement, edges, dependencies=()):
    return dict(id=key, name=name, params=params, returns=returns, overflow=overflow,
                expression=expression, oracle=oracle, requirement=requirement, edges=edges,
                dependencies=dependencies)


NUM = [("x", INT), ("y", INT)]
GUARD = [("flag", BOOL), *NUM]
PAIRS = [
    fn("sum", "Sum", NUM, INT, True, ("add", X, Y), lambda x, y: checked(x+y),
       "Return x plus y, with overflow for a result outside i32.", [(3, 4), (HIGH, 1), (LOW, -1), (LOW, 0)]),
    fn("difference", "Difference", NUM, INT, True, ("sub", X, Y), lambda x, y: checked(x-y),
       "Return x minus y in that order, with signed i32 overflow.", [(3, 4), (LOW, 1), (HIGH, -1), (-1, 4)]),
    fn("product", "Product", NUM, INT, True, ("mul", X, Y), lambda x, y: checked(x*y),
       "Return the signed i32 product, with overflow outside i32.", [(LOW, -1), (HIGH, 2), (LOW, 0), (-8, 7)]),
    fn("less", "Less", NUM, BOOL, False, ("lt", X, Y), lambda x, y: x < y,
       "Return true exactly when signed x is strictly less than y.", [(LOW, HIGH), (0, 0), (1, -1), (-9, -3)]),
    fn("at_most", "AtMost", NUM, BOOL, False, ("le", X, Y), lambda x, y: x <= y,
       "Return true exactly when signed x is less than or equal to y.", [(LOW, HIGH), (10, 10), (10, 9), (-1, 0)]),
    fn("equal_int", "EqualInt", NUM, BOOL, False, ("eq", X, Y), lambda x, y: x == y,
       "Return true exactly when x equals y.", [(LOW, LOW), (HIGH, HIGH), (0, -1), (-1, -2)]),
    fn("equal_bool", "EqualBool", [("x", BOOL), ("y", BOOL)], BOOL, False, ("eq", X, Y), lambda x, y: x == y,
       "Return true when the two boolean inputs have the same value.", list(itertools.product([False, True], repeat=2))),
    fn("guarded_sub", "GuardedSub", GUARD, INT, True, ("if", FLAG, ("sub", X, Y), X),
       lambda flag, x, y: checked(x-y) if flag else x,
       "When flag is true, return checked x minus y. Otherwise return x without performing subtraction.",
       [(True, LOW, 1), (False, LOW, 1), (True, 8, 2), (False, 8, 2)]),
    fn("signed_min", "SignedMin", NUM, INT, False, ("if", ("lt", X, Y), X, Y), min,
       "Return the smaller signed input. Equal inputs return their shared value.",
       [(LOW, HIGH), (HIGH, LOW), (10, 10), (0, -1)]),
    fn("pick_signed", "PickSigned", GUARD, INT, False, ("if", FLAG, X, Y),
       lambda flag, x, y: x if flag else y,
       "Return x when flag is true, otherwise return y.",
       [(True, LOW, HIGH), (False, LOW, HIGH), (True, -3, 0), (False, 0, -3)]),
]

EXTRA = [
    fn("forward_sub", "ForwardSub", NUM, INT, True, ("call", "difference", Y, X),
       lambda x, y: checked(y-x), "Call Difference(y, x).", [(3, 1), (LOW, 0), (0, LOW), (HIGH, -1)],
       ("difference",)),
    fn("call_guard", "CallGuard", GUARD, INT, True,
       ("if", FLAG, ("call", "product", X, Y), ("const", INT, 0)),
       lambda flag, x, y: checked(x*y) if flag else 0, "Call Product only when flag is true.",
       [(False, HIGH, 3), (True, HIGH, 3), (True, -7, 9), (False, LOW, -1)], ("product",)),
]


def expression(tree):
    ids = itertools.count(1)

    def encode(node):
        op, *parts = node
        result = {"id": f"n{next(ids)}", "op": op}
        if op == "arg":
            return {**result, "parameter": parts[0]}
        if op == "const":
            return {**result, "type": parts[0], "value": parts[1]}
        if op == "call":
            return {**result, "function": parts[0], "args": [encode(item) for item in parts[1:]]}
        if op == "if":
            return {**result, **dict(zip(("condition", "then", "else"), map(encode, parts), strict=True))}
        return {**result, "left": encode(parts[0]), "right": encode(parts[1])}

    return encode(tree)


def documents(key, functions):
    module = {"schemaVersion": "0.1", "moduleId": key, "functions": []}
    contract = copy.deepcopy(module)
    for function in functions:
        signature = dict(id=function["id"], name=function["name"],
                         parameters=[{"id": name, "type": kind} for name, kind in function["params"]],
                         returns=function["returns"], effects=[])
        failures = ["overflow"] if function["overflow"] else []
        module["functions"].append(dict(signature, failures=failures, body=expression(function["expression"])))
        contract["functions"].append(dict(signature, allowedFailures=failures))
    return module, contract


def expected(fn_spec, args):
    try:
        return {"value": fn_spec["oracle"](*args)}
    except OverflowError:
        return {"failure": "overflow"}


def cases(functions, seed_count):
    vectors = []
    seen = set()

    def append(function, arguments, origin):
        key = (function["id"], tuple(arguments))
        if key in seen:
            return
        seen.add(key)
        vectors.append(dict(caseId=f"{origin}_{len(vectors)+1:03}", function=function["id"],
                            arguments=arguments, expected=expected(function, arguments)))

    for function in functions:
        for arguments in function["edges"]:
            append(function, arguments, "edge")

    rng = random.Random(CORPUS_SEED)
    target = len(vectors) + seed_count
    for index in itertools.count():
        if len(vectors) == target:
            break
        function = functions[index % len(functions)]
        arguments = []
        for _, kind in function["params"]:
            if kind == BOOL:
                arguments.append(bool(rng.randrange(2)))
            elif index % 3 == 0:
                arguments.append(rng.randint(-1000, 1000))
            else:
                arguments.append(rng.randint(LOW, HIGH))
        append(function, arguments, "seed")
    return vectors


def build(output):
    output.mkdir(parents=True)
    hashes, positive, negative, studies = {}, [], [], []

    def put(path, data):
        full = output / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(data)
        hashes[path] = digest(data)
        return path

    def ir(key, functions, parent):
        module, contract = documents(key, functions)
        candidate = put(f"{parent}/{key}.air.json", json_bytes(module))
        policy = put(f"{parent}/{key}.contract.json", json_bytes(contract))
        positive.append(dict(id=key, candidate=candidate, contract=policy))
        return module, policy

    expanded, policy = ir("expanded", [*EXTRA, *PAIRS], "positive")
    vectors = cases([*EXTRA, *PAIRS], 100)
    diff_cases = put("expanded.cases.json", json_bytes(vectors))

    for function in PAIRS:
        _, trial_policy = ir(function["id"], [function], "paired")
        trial_vectors = cases([function], 0 if all(kind == BOOL for _, kind in function["params"]) else 4)
        trial_cases = put(f"paired/{function['id']}.cases.json", json_bytes(trial_vectors))
        studies.append(dict(id=function["id"], contract=trial_policy, cases=trial_cases,
                            requirement=function["requirement"]))

    for index, value in enumerate([LOW, LOW+1, -1234, -1, 0, 1, 2, 1023, HIGH-1, HIGH], 1):
        key = f"constant_{index:02}"
        literal = fn(key, f"Constant{index}", [], INT, False, ("const", INT, value),
                     lambda: value, "", [])
        ir(key, [literal], "positive")

    base, base_policy = documents("negative", [PAIRS[0]])
    base_policy_path = put("negative/negative.contract.json", json_bytes(base_policy))

    def fail(name, action, code, exit_code=2):
        candidate = copy.deepcopy(base)
        action(candidate, candidate["functions"][0], candidate["functions"][0]["body"])
        reject_bytes(name, json_bytes(candidate), code, exit_code)

    def reject_bytes(name, data, code, exit_code=2):
        path = put(f"negative/{name}.air.json", data)
        negative.append(dict(id=name, candidate=path, contract=base_policy_path,
                             code=code, exitCode=exit_code))

    fail("version", lambda m,f,b: m.update(schemaVersion="0.2"), "AIR1001")
    fail("operator", lambda m,f,b: b.update(op="divide"), "AIR1001")
    fail("unknown_field", lambda m,f,b: b.update(native="extra"), "AIR1001")
    fail("missing_body", lambda m,f,b: f.pop("body"), "AIR1001")
    fail("wrong_return", lambda m,f,b: f.update(returns=BOOL), "AIR2001")
    fail("parameter_missing", lambda m,f,b: b["left"].update(parameter="absent"), "AIR2002")
    fail("node_id_collision", lambda m,f,b: b["right"].update(id=b["left"]["id"]), "AIR2002")
    fail("param_id_collision", lambda m,f,b: f["parameters"][1].update(id="x"), "AIR2002")
    fail("function_id_collision", lambda m,f,b: m["functions"].append(copy.deepcopy(f)), "AIR2002")
    fail("export_name_collision", lambda m,f,b: m["functions"].append(dict(f, id="other")), "AIR2002")
    fail("remaining_effect", lambda m,f,b: f.update(effects=["io"]), "AIR3002", 3)
    fail("missing_failure", lambda m,f,b: f.update(failures=[]), "AIR3003", 3)
    fail("module_drift", lambda m,f,b: m.update(moduleId="other"), "AIR3002", 3)
    fail("export_drift", lambda m,f,b: f.update(name="Other"), "AIR3002", 3)
    fail("param_order_drift", lambda m,f,b: f["parameters"].reverse(), "AIR3002", 3)
    fail("empty_module", lambda m,f,b: m.update(functions=[]), "AIR1002")
    fail("function_limit", lambda m,f,b: m.update(functions=[f]*65), "AIR1002")
    fail("parameter_limit", lambda m,f,b: f.update(parameters=[{"id": f"x{i}", "type": INT} for i in range(17)]), "AIR1002")
    fail("arity", lambda m,f,b: f.update(body=expression(("call", "sum", X))), "AIR2001")
    fail("self_recursion", lambda m,f,b: f.update(body=expression(("call", "sum", X, Y))), "AIR2003")
    fail("unknown_call", lambda m,f,b: f.update(body=expression(("call", "missing", X, Y))), "AIR2002")
    fail("constant_bounds", lambda m,f,b: f.update(body=expression(("const", INT, HIGH+1))), "AIR1001")
    fail("bool_arithmetic", lambda m,f,b: f.update(body=expression(("mul", ("const", BOOL, False), Y))), "AIR2001")
    fail("branch_types", lambda m,f,b: f.update(body=expression(("if", ("const", BOOL, True), X, ("const", BOOL, False)))), "AIR2001")
    tree = X
    for _ in range(33):
        tree = ("add", tree, Y)
    fail("depth", lambda m,f,b: f.update(body=expression(tree)), "AIR1002")
    raw = json_bytes(base)
    reject_bytes("duplicate_key", b'{"schemaVersion":"0.1",' + raw[1:], "AIR1001")
    reject_bytes("bom", b"\xef\xbb\xbf" + raw, "AIR1001")
    reject_bytes("bad_utf8", b"\xff" + raw, "AIR1001")
    reject_bytes("oversize", raw + b" " * 262145, "AIR1002")
    reject_bytes("json_depth", b"["*129 + b"0" + b"]"*129, "AIR1002")
    original_case, original_contract = "source/sample.air.json", "source/sample.contract.json"
    put(original_case, (SEEDS/"sample.air.json").read_bytes())
    put(original_contract, (SEEDS/"sample.contract.json").read_bytes())
    positive.insert(0, dict(id="original", candidate=original_case, contract=original_contract))
    for suffix, code, exit_code in [("type", "AIR2001", 2), ("op", "AIR1001", 2), ("recursion", "AIR2003", 2),
                                    ("contract", "AIR3002", 3), ("failures", "AIR3003", 3)]:
        name = f"invalid-{suffix}.air.json"
        path = put(f"source/{name}", (SEEDS/name).read_bytes())
        negative.append(dict(id=f"original_{suffix}", candidate=path, contract=original_contract,
                             code=code, exitCode=exit_code))

    return dict(seed=CORPUS_SEED, sha256=hashes, positive=positive, negative=negative, studies=studies,
                expanded=dict(candidate="positive/expanded.air.json", contract=policy, cases=diff_cases),
                edgeCount=sum(row["caseId"].startswith("edge_") for row in vectors),
                fixedSeedCount=100)
