"""Run real CLI failure and differential checks for the reusable policy tool."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"scripts"))
from air_policy import digest, json_bytes

FEATURE = ROOT/"specs/010-air-policy-edit"
CLI = ROOT/"src/AIRSharp.Cli/bin/Release/net10.0/air.exe"
TOOL = ROOT/"scripts/air_policy.py"
SOURCE = FEATURE/"example.policy.json"
PATCH = FEATURE/"example.patch.json"
CONTRACT = FEATURE/"example.contract.json"
ENV = dict(os.environ,AIRSHARP_ISOLATION="wsl-ubuntu",
           DOTNET_CLI_HOME=str(ROOT/".tooling/dotnet"),NUGET_PACKAGES=str(ROOT/".tooling/nuget/packages"))


def run(command):
    start = time.perf_counter()
    p = subprocess.run([str(a) for a in command],cwd=ROOT,env=ENV,encoding="utf8",capture_output=True,timeout=120)
    return dict(exit=p.returncode,stdout=json.loads(p.stdout),stderr=p.stderr,seconds=time.perf_counter()-start)


def sha(path):
    return digest(path.read_bytes())


def main(out):
    out.mkdir(parents=True)
    checks = []
    tool = [sys.executable,"-B",TOOL]
    entry = ["--entry","evaluate","--contract",CONTRACT,"--contract-sha256",sha(CONTRACT)]
    result = run([*tool,"inspect",SOURCE,"--allow","handling"])
    assert result["exit"]==0
    auth=out/"authorization.json"
    auth.write_bytes(json_bytes(result["stdout"]))
    checks.append(dict(id="valid-authorization",result=result))
    anchor = ["--authorization",auth,"--authorization-sha256",sha(auth)]

    cases = [("outside",b'{"set":{"handling":40,"enabled":false}}',"POL2001"),
             ("type",b'{"set":{"handling":true}}',"POL2003"),
             ("duplicate",b'{"set":{"handling":40,"handling":50}}',"POL1001"),
             ("value-range",b'{"set":{"handling":2147483648}}',"POL1002"),
             ("method-override",b'{"set":{"handling":40},"body":"0"}',"POL1001")]
    for name, raw, code in cases:
        patch,dest=out/f"{name}.patch.json",out/f"{name}.policy.json"
        patch.write_bytes(raw)
        result=run([*tool,"apply",SOURCE,*entry,*anchor,"--patch",patch,"--out",dest])
        assert result["exit"]==2 and result["stdout"]["code"]==code and not dest.exists(),result
        checks.append(dict(id=name,result=result))

    dest=out/"handled.policy.json"
    initial=SOURCE.read_bytes()
    stored_hash=sha(SOURCE)
    result=run([*tool,"apply",SOURCE,*entry,*anchor,"--patch",PATCH,"--out",dest])
    assert result["exit"]==0 and sha(SOURCE)==stored_hash
    before,after=json.loads(initial),json.loads(dest.read_bytes())
    assert after==dict(before,literals={**before["literals"],"handling":40})
    checks.append(dict(id="authorized-change",result=result))
    after_bytes=dest.read_bytes()
    result=run([*tool,"apply",SOURCE,*entry,*anchor,"--patch",PATCH,"--out",dest])
    assert result["exit"]==2 and result["stdout"]["code"]=="POL2004" and dest.read_bytes()==after_bytes
    checks.append(dict(id="no-overwrite",result=result))

    stale=out/"stale.json"
    stale.write_bytes(initial+b" ")
    fresh=out/"should-not-exist.json"
    result=run([*tool,"apply",stale,*entry,*anchor,"--patch",PATCH,"--out",fresh])
    assert result["exit"]==2 and result["stdout"]["code"]=="POL2002" and not fresh.exists()
    checks.append(dict(id="stale-source",result=result))

    result=run([*tool,"apply",SOURCE,*entry,"--authorization",auth,"--authorization-sha256","0"*64,
                "--patch",PATCH,"--out",fresh])
    assert result["exit"]==2 and result["stdout"]["code"]=="POL2002" and not fresh.exists()
    checks.append(dict(id="invalid-authorization-hash",result=result))

    for name, policy, value in (("before",SOURCE,35),("after",dest,50)):
        candidate=out/f"{name}.air.json"
        result=run([*tool,"emit",policy,*entry,"--out",candidate])
        assert result["exit"]==0 and result["stdout"]["acceptance"]=="not-run"
        checks.append(dict(id=f"emit-{name}",result=result))
        corpus=out/f"{name}.cases.json"
        cases=[(-2147483648,{"value":-2147483648}),(-1,{"value":-1}),
               (10,{"value":value}),(2147483647,{"failure":"overflow"})]
        corpus.write_bytes(json_bytes([dict(caseId=f"case_{n}",function="evaluate",arguments=[x],expected=y)
                                      for n,(x,y) in enumerate(cases,1)]))
        conformance=out/f"{name}-conformance"
        result=run([CLI,"conformance-wasm",candidate,"--contract",CONTRACT,
                    "--approved-sha256",sha(CONTRACT),"--cases",corpus,
                    "--approved-cases-sha256",sha(corpus),"--out",conformance,"--json"])
        assert result["exit"]==0,result
        observed=json.loads((conformance/"conformance.json").read_bytes())["cases"]
        assert len(observed)==len(cases) and all(r["expected"]==r["reference"]==r["cil"]==r["wasm"] for r in observed)
        checks.append(dict(id=f"isolated-{name}",result=result,cases=observed))
    (out/"result.json").write_bytes(json_bytes(checks))
    print(len(checks),"checks; 8 reference/CIL/Wasmtime cases")


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
