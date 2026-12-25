"""Matched minimal-response controls and one native read capability check."""
import argparse
import json
from pathlib import Path

from codex_exec import BOUND_SCHEMA, ask
from common import BLOCKED, ROOT, write

VALUE=dict(policy="control",implementation="0",forward=["cash","issued"],select="callers")
PROMPT="Reply with exactly this JSON object. Do not use tools. "+json.dumps(VALUE,separators=(",",":"))


def controls(work,preflight_source,mcp=False,probe_only=False):
    work.mkdir(parents=True)
    rows=[]
    for repeat in (() if probe_only else range(1,4)):
        for shell in ((True,False) if repeat%2 else (False,True)):
            if BLOCKED.is_set():
                break
            mode="general" if shell else "specialized"
            response,turn,tools=ask(work/f"minimal-{repeat}-{mode}",PROMPT,shell and not mcp,mcp=mcp and shell)
            try:
                valid=json.loads(response)==VALUE
            except (ValueError,TypeError):
                valid=False
            rows.append(dict(repeat=repeat,mode=mode,ok=valid and not tools and turn["exit"]==0 and
                             turn["completedTurns"]==1,turn=turn))
            print(mode,repeat,rows[-1]["ok"],turn["usage"],flush=True)
    if not probe_only:
        write(work/"controls.json",rows)
    if preflight_source is not None and not BLOCKED.is_set():
        instruction=("Use the quote_reader read tool to read policies/sable.cs." if mcp else
                     "Use the read-only shell to read src/policies/sable.cs.")
        query=(instruction+" In the policy field return the label shown in the file. "
               'For the other fields use {"implementation":"0","forward":["cash","issued"],"select":"callers"}.')
        response,turn,tools=ask(work/"native-probe",query,not mcp,preflight_source,mcp=mcp)
        try:
            label=json.loads(response)["policy"]
        except (ValueError,TypeError,KeyError):
            label=None
        ok=(label=="Alpine" and any(t.get("exit")==0 and "Alpine" in t.get("output","") for t in tools)
            and turn["exit"]==0 and turn["sourceUnchanged"])
        write(work/"native-probe.json",dict(ok=ok,turn=turn))
        print("Native tool preflight",ok,flush=True)


def host_bound_controls(work):
    work.mkdir(parents=True)
    value={key:val for key,val in VALUE.items() if key!="policy"}
    prompt="Reply with exactly this JSON object. Do not use tools. "+json.dumps(value,separators=(",",":"))
    rows=[]
    for repeat in range(1,4):
        if BLOCKED.is_set():
            break
        response,turn,tools=ask(work/f"minimal-{repeat}-host-bound",prompt,False,schema=BOUND_SCHEMA)
        try:
            valid=json.loads(response)==value
        except (ValueError,TypeError):
            valid=False
        rows.append(dict(repeat=repeat,mode="host-bound",ok=valid and not tools and turn["exit"]==0 and
                         turn["completedTurns"]==1,turn=turn))
    write(work/"controls.json",rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--preflight-source",type=Path)
    parser.add_argument("--mcp",action="store_true")
    parser.add_argument("--probe-only",action="store_true")
    parser.add_argument("--host-bound",action="store_true")
    args=parser.parse_args()
    out=args.output.resolve()
    if not out.is_relative_to(ROOT/"artifacts"):
        parser.error("Use a new artifact path.")
    if args.host_bound:
        host_bound_controls(out)
    else:
        controls(out,args.preflight_source,args.mcp,args.probe_only)
