"""Offline regression controls. These authored outputs are outside the model sample."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / "cross-domain"))

from design016 import lower, read, sha, write
from gate016 import adjudicate, bind, decode
from study016 import ARTIFACT, REFERENCE, registered, verify_lock
import air_edit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ARTIFACT / "offline")
    root = parser.parse_args().output
    frozen = ARTIFACT / "frozen"
    locked = read(REFERENCE)
    assert registered(frozen) == locked
    verify_lock(frozen, locked["frozenSHA256"])
    root.mkdir(parents=True)
    source = frozen / "source/inventory/n10/s0"
    original, contract = ((source / f).read_bytes() for f in ("initial.air.json", "contract.json"))
    allowed = read(source / "scope.json")
    reports = []
    expression = lower("0")

    def reject(label, expected, apply):
        try:
            apply()
        except ValueError as error:
            message = getattr(error, "code", str(error))
            assert message == expected, (label, message, expected)
            reports.append(dict(treatment=label, rejected=message))
        else:
            raise AssertionError(f"Unexpected acceptance: {label}")

    for name, targets in (("empty", []), ("omitted", allowed[:-1]), ("excess", allowed + ["unchanged"]),
                          ("foreign", [*allowed[:-1], "unchanged"]), ("duplicate", [*allowed[:-1], allowed[0]])):
        reject(name, "authorization-scope", lambda: bind(original, contract, targets, allowed, expression, 1))
    for verb, expected, append in (("model-scope", "command-shape-or-model-scope", {"select": []}),
                                   ("model-contract", "command-shape-or-model-scope", {"contract": "excess"}),
                                   ("wrong-forward", "command-order-or-forward", {"forward": ["issued", "flag"]})):
        first = dict(id="activate", implementation="0", forward=["flag", "issued"])
        first.update(append)
        second = dict(id="refine", implementation="0", forward=[])
        reject(verb, expected, lambda: decode(json.dumps({"commands": [first, second]})))
    selectors = [dict(op="ReplaceFunction", function="policy")]
    approved = air_edit.authorize(original, contract, selectors)
    reject("stale source", "EDIT2001", lambda: air_edit.transform(original + b" ", contract,
           {"operations": [dict(selectors[0], body=expression)]}, approved))
    reject("wrong type", "EDIT2003", lambda: bind(original, contract, allowed, allowed, lower("true"), 1))
    row = dict(domain="inventory", task=1, size=10)
    response = {"commands": [
        dict(id="activate", forward=["flag", "issued"],
             implementation="(if issued (if (lt a b) 0 (sub a b)) (if flag (if (lt (sub a b) 3) 0 (sub (sub a b) 3)) (if (lt a b) 0 (sub a b))))"),
        dict(id="refine", forward=[], implementation="(if issued (if (lt a b) 0 (sub a b)) (if flag (if (lt a 20) (if (lt a b) 0 (sub a b)) (if (lt (sub a b) 3) 0 (sub (sub a b) 3))) (if (lt a b) 0 (sub a b))))"),
    ]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        positive = adjudicate(frozen, row, json.dumps(response), root / "valid", pool)
        assert positive["ok"], positive
        response["commands"][0]["implementation"] = "0"
        invalid = adjudicate(frozen, row, json.dumps(response), root / "wrong-behavior", pool)
        assert not invalid["ok"] and len(invalid["stages"]) == 1 and invalid["reason"] == "oracle", invalid
        assert "issued" in invalid["stages"][0]["mismatchCategories"]
    verify_lock(frozen, locked["frozenSHA256"])
    write(root / "controls.json", dict(rejected=reports, oracleRejections=[invalid], positive=[positive],
                                    inputLockSHA256=sha(frozen / "lock.json")))
    print(f"{len(reports) + 1} rejection controls, 1 two-stage positive control")


if __name__ == "__main__":
    main()
