"""Offline positive, range, grammar and independent-oracle gates for both languages."""
from concurrent.futures import ThreadPoolExecutor
import argparse
from pathlib import Path
import json

from design017 import ROOT016, ROOT017, read, sha, write
from gate017 import csharp_edit, score
from corpus import csharp


def response(first, second):
    return json.dumps({"commands": [
        dict(id="activate", implementation=first, forward=["flag", "issued"]),
        dict(id="refine", implementation=second, forward=[]),
    ]})


def controls(out):
    from study017 import REFERENCE, register
    assert register(ROOT017 / "frozen") == read(REFERENCE)
    out.mkdir(parents=True)
    row = dict(domain="inventory", task=1, size=10)
    frozen = ROOT016 / "source/inventory/n10/s0"
    initial = read(frozen / "initial.air.json")
    approved = read(frozen / "scope.json")
    formulas = {
        "cs": (
            "issued || !flag ? (a < b ? 0 : a - b) : (a - b < 3 ? 0 : a - b - 3)",
            "issued || !flag || a < 20 ? (a < b ? 0 : a - b) : (a - b < 3 ? 0 : a - b - 3)"),
        "air": (
            "(if issued (if (lt a b) 0 (sub a b)) (if flag (if (lt (sub a b) 3) 0 (sub (sub a b) 3)) (if (lt a b) 0 (sub a b))))",
            "(if issued (if (lt a b) 0 (sub a b)) (if flag (if (lt a 20) (if (lt a b) 0 (sub a b)) (if (lt (sub a b) 3) 0 (sub (sub a b) 3))) (if (lt a b) 0 (sub a b))))")
    }
    illegal = {
        "cs": ("a.ToString()", "unchecked(a + b)", "a; b", "true", "a.ToString() is string", "a /* comment */"),
        "air": ("(unknown a b)", "(call Legacy a b)", "0 0", "true"),
    }
    reports = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for arm, terms in formulas.items():
            folder = out / arm

            def attempt(label, payload):
                target = folder / label
                target.mkdir(parents=True)
                return score(row, arm, payload, target, pool)

            proof = attempt("positive", response(*terms))
            assert proof["ok"], proof
            reports[arm] = dict(positive=proof, rejected=[])
            for i, formula in enumerate(illegal[arm], 1):
                negative = attempt(f"syntax-{i}", response(formula, terms[1]))
                assert not negative["ok"] and negative["reason"] in ("format", "edit", "build"), negative
                reports[arm]["rejected"].append(dict(label=f"syntax-{i}", reason=negative["reason"]))
            ambiguity = response(*terms).replace('"forward": []', '"forward": [], "select": []')
            for label, payload, expected in (("scope-from-model", ambiguity, "format"),
                                             ("oracle", response("0", terms[1]), "oracle")):
                negative = attempt(label, payload)
                assert not negative["ok"] and negative["reason"] == expected, negative
                reports[arm]["rejected"].append(dict(label=label, reason=negative["reason"]))
    denied = 0
    for invalid in ([], approved[:-1], approved + ["unchanged"], [*approved[:-1], approved[0]]):
        try:
            csharp_edit(csharp(initial), initial, invalid, "0", 1)
        except ValueError:
            denied += 1
    assert denied == 4
    write(out / "controls.json", dict(ok=True, registeredSHA256=sha(REFERENCE), arms=reports, csScopeDenied=denied))
    print("Successful two-stage controls:", len(reports), "rejected controls:",
          denied + sum(len(p["rejected"]) for p in reports.values()), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT017 / "offline")
    controls(parser.parse_args().output)
