"""Exercise the retrieval CLI, scope limits and the live CLR acceptance gate."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from corpus import CHANGED, ROOT, TARGET, read, sha, write
from experiment import edit_air, edit_cs, lookup
from runtime import build_and_check, files, isolated


def verify(base, output):
    fs = files(base, 100, TARGET)
    checks = {}

    def command(*args):
        cmd = [sys.executable, "-B", str(ROOT/"scripts/air_context.py"), *map(str,args)]
        run = subprocess.run(cmd, capture_output=True, encoding="utf8", timeout=20)
        return dict(command=cmd, exit=run.returncode, output=json.loads(run.stdout), stderr=run.stderr)

    with TemporaryDirectory(dir=base) as temp:
        area = Path(temp)
        root = area/"catalog"
        root.mkdir()
        for key in ("air", "contract"):
            shutil.copy2(fs[key],root/fs[key].name)
        index = area/"index.json"
        checks["index"] = command("index",root,"--index",index)
        expected = sha(index)

        def query(stamp, *extra, names=CHANGED):
            return command("query",root,"--index",index,"--index-sha256",stamp,
                           "--profile",TARGET,"--read",*names,*extra)

        checks["closure"] = query(expected)
        checks["rootsOnly"] = query(expected,"--without-dependencies")
        checks["wrongHash"] = query("0"*64)
        checks["unknownRoot"] = query(expected,names=("missing",))
        checks["duplicateRoots"] = query(expected,names=(CHANGED[0],CHANGED[0]))
        checks["existingDestination"] = command("index",root,"--index",index)
        assert len(checks["closure"]["output"]["context"]["entries"]) == 10
        assert len(checks["rootsOnly"]["output"]["context"]["entries"]) == 4
        assert sha(index) == expected
        original = (root/fs["air"].name).read_bytes()
        (root/fs["air"].name).write_bytes(original+b" ")
        checks["staleSource"] = query(expected)
        (root/fs["air"].name).write_bytes(original)
        (root/fs["contract"].name).write_bytes(fs["contract"].read_bytes()+b" ")
        checks["staleContract"] = query(expected)
        outside = read(index)
        outside["profiles"][TARGET]["source"] = "../outside.air.json"
        shutil.copy2(fs["air"],area/"outside.air.json")
        write(index,outside)
        checks["escape"] = query(sha(index))

    denial = dict(wrongHash="CONTEXT2001", unknownRoot="CONTEXT1002", duplicateRoots="CONTEXT1001",
                  existingDestination="POL2004", staleSource="POL2002", staleContract="POL2002", escape="CONTEXT1001")
    for case, code in denial.items():
        assert checks[case]["exit"] == 2 and checks[case]["output"]["code"] == code, case

    request = dict(find=TARGET, read=list(CHANGED), follow=True)
    direct, _ = lookup(base,dict(scale=100,mode="air"),request)
    indexed, _ = lookup(base,dict(scale=100,mode="index"),request)
    assert direct == indexed
    checks["sameContext"] = dict(entries=len(indexed["entries"]), equal=True)
    source, contract = fs["air"].read_bytes(), fs["contract"].read_bytes()
    for case, callback in (
        ("foreignCsCall",lambda:edit_cs(fs["cs"].read_bytes(),read(fs["contract"]),
                                      dict(edits=dict.fromkeys(CHANGED,"Environment.Exit(0)")))),
        ("foreignAirCall",lambda:edit_air(source,contract,dict(edits=dict.fromkeys(CHANGED,"(external 0)")),"air")),
        ("wrongLocalType",lambda:edit_air(source,contract,dict(vip=True,shippingCondition="true",
                  couponCondition="true",couponThen="0",vatBody="0"),"index")),
    ):
        try:
            callback()
        except ValueError as error:
            checks[case] = dict(rejected=True,error=str(error))
        else:
            raise AssertionError(case)

    work = base/"verification"
    changed = read(base/"scale-100"/"changed-oracle.json")
    # Baseline code builds but must not satisfy the new independent policy oracle.
    check = build_and_check("air",fs["air"],fs["contract"],changed,work/"wrong-policy.dll")
    assert check["build"]["exit"] == 0 and not check["ok"] and check["isolation"]["differences"]
    checks["wrongPolicy"] = check
    missing = isolated(work/"missing.dll",changed)
    assert not missing["ok"] and missing["call"]["exit"] != 0
    checks["missingModule"] = missing
    write(output,checks)
    print(f"{len(checks)} tool and isolation checks passed.")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    verify(args.base.resolve(),args.output)
