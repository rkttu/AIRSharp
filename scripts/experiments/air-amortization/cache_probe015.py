"""Measure actual cache receipts for matched prefix/suffix no-work probes."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from client015 import evidence, invoke
from protocol015 import BLOCKED, prompt, sha, write


def run(base):
    contract_path=base/"frozen"/"contract.txt"
    contract=contract_path.read_text(encoding="utf8")
    output=base/"cache-probe"
    output.mkdir()
    rows=[]
    for repeat in (1,2):
        for mode in (("K","S") if repeat==1 else ("S","K")):
            for ordinal in (1,2):
                if BLOCKED.is_set():
                    break
                marker=str(700+repeat*10+ordinal)
                goal={"commands":[{"id":"cash-rounding","implementation":marker,
                                  "forward":["cash","issued"],"select":"callers"}]}
                work="This is an inert cache control. Output exactly "+json.dumps(goal,separators=(",",":"))
                text=prompt(mode,contract,work)
                with TemporaryDirectory(prefix="air-015-prefix-") as directory:
                    answer,turn=invoke(output/f"r{repeat}-{mode}-{ordinal}",Path(directory),text,True)
                try:
                    ok=evidence(turn) and json.loads(answer)==goal
                except (TypeError,ValueError):
                    ok=False
                rows.append(dict(arm=mode,repeat=repeat,ordinal=ordinal,ok=ok,turn=turn))
    write(output/"observations.json",dict(contractSha256=sha(contract_path),rows=rows,accountStop=BLOCKED.is_set()))
    print("Cache controls",sum(r["ok"] for r in rows),"/",len(rows),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base",type=Path)
    run(cli.parse_args().base.resolve())
