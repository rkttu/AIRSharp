"""Run the registered two-change experiment and keep every attempted state."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import time

from protocol015 import ARMS, BLOCKED, BOUND_SCHEMA, FIELDS, FLAGS, HERE, MODEL, ROOT, SCHEMA, STEPS, now, prompt, read, sha, task, write
from air_policy import parse_json
from baseline import verify_locks
from client015 import evidence, invoke
from gate015 import freeze, stage1, stage2
from surface import prepare


class ProposalError(ValueError):
    def __init__(self,category):
        super().__init__(category)
        self.category=category


def decode(raw,expected,scope,receipt,bound=False):
    try:
        value=parse_json(raw.strip().encode())
    except (ValueError,AttributeError) as e:
        raise ProposalError("format") from e
    if type(value) is not dict or set(value)!={"commands"} or type(value["commands"]) is not list:
        raise ProposalError("format")
    commands=value["commands"]
    fields=set(FIELDS)-({"select"} if bound else set())
    if any(type(c) is not dict or set(c)!=fields for c in commands):
        raise ProposalError("format")
    if [c["id"] for c in commands]!=list(expected):
        raise ProposalError("identifier-or-order")
    for c in commands:
        if (type(c["implementation"]) is not str or not 0<len(c["implementation"])<=2200
                or c["forward"] != (["cash","issued"] if c["id"]==STEPS[0] else [])):
            raise ProposalError("operation")
        if bound:
            c["select"]="callers"
        given=c["select"]
        if given=="callers":
            continue
        if (type(given) is not list or not all(type(id_) is str and re.fullmatch(r"q_[a-f0-9]{7}",id_) for id_ in given)
                or len(set(given))!=len(given)):
            raise ProposalError("scope-format")
        missing,extra=sorted(set(scope)-set(given)),sorted(set(given)-set(scope))
        if missing or extra:
            receipt.update(missing=missing,extra=extra)
            raise ProposalError("scope")
    return commands


def run_trial(original,out,row,profiles,locked,pool,contract):
    target=out/"trials"/row["id"]
    target.mkdir(parents=True)
    wall=time.perf_counter()
    started=now()
    arm=row["arm"]
    bound=row.get("boundScope",False)
    context,scope,reads=prepare(original,row["label"],locked["index"])
    public={k:v for k,v in context.items() if k!="policy"}
    scenario=dict(row,mode="index")
    groups=(STEPS,) if arm=="B" else tuple((step,) for step in STEPS)
    turns,receipts=[],[]
    previous=None
    staged_path=None
    thread=None
    complete=True
    with TemporaryDirectory(prefix="air-015-trial-") as directory:
        workspace=Path(directory)
        for ordinal,group in enumerate(groups,1):
            approved=False
            fail=""
            for retry in (1,2):
                if BLOCKED.is_set():
                    break
                attempt=target/f"g{ordinal}-attempt-{retry}"
                attempt.mkdir()
                beginning=time.perf_counter()
                receipt=dict(group=ordinal,attempt=retry,commands=list(group),states=[],status="failed",failure=None,
                             missing=[],extra=[])
                resume=thread if arm=="R" else None
                work=task(row["label"],group,None if resume else previous)
                if not resume:
                    work+="\n조회 계약 요약 "+json.dumps(public,ensure_ascii=False,separators=(",",":"))
                else:
                    work+="\n앞서 승인한 식과 공개 계약을 이어서 사용합니다."
                note="\n직전 시도 검사 실패 항목 "+fail if fail else ""
                instruction=prompt(arm,contract,work,note,continued=bool(resume))
                receipt.update(contractBytes=0 if resume else len(contract.encode()),
                    taskBytes=len(work.encode()),diagnosticBytes=len(note.encode()),context=reads)
                try:
                    raw,meta=invoke(attempt/"codex",workspace,instruction,arm!="P",persist=arm=="R",resume=resume,
                                    schema=BOUND_SCHEMA if bound else SCHEMA)
                    turns.append(meta)
                    receipt["turn"]=len(turns)
                    if not evidence(meta):
                        raise ProposalError("turn-or-resume")
                    if arm=="R":
                        thread=meta["threadId"]
                    commands=decode(raw,group,scope,receipt,bound)
                    write(attempt/"commands.json",commands)
                    first_dir,first_expr=staged_path,previous
                    for command in commands:
                        step=command["id"]
                        folder=attempt/step
                        folder.mkdir()
                        r=dict(step=step,status="failed",queueSeconds=0)
                        state_start=time.perf_counter()
                        receipt["states"].append(r)
                        try:
                            if step==STEPS[0]:
                                stage1(original,scenario,profiles,context["policy"],scope,command,folder,pool,r)
                                first_dir,first_expr=folder,command["implementation"]
                            else:
                                stage2(original,out,row,profiles,context["policy"],scope,command,first_dir,folder,pool,r)
                            r["status"]="passed"
                        finally:
                            r["seconds"]=time.perf_counter()-state_start
                    staged_path,previous=first_dir,first_expr
                    receipt["status"]="passed"
                    approved=True
                except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:
                    fail=getattr(e,"category","acceptance")
                    receipt.update(failure=fail,problem=str(e)[:220])
                receipt["seconds"]=time.perf_counter()-beginning
                receipts.append(receipt)
                write(attempt/"receipt.json",receipt)
                if approved:
                    break
            if not approved:
                complete=False
                break
    raw=time.perf_counter()-wall
    queue=sum(s.get("queueSeconds",0) for r in receipts for s in r["states"])
    result=dict(**row,status="passed" if complete else ("failed" if receipts else "not-run"),startedAt=started,
                seconds=raw-queue,secondsWithQueue=raw,queueSeconds=queue,turns=turns,attempts=receipts)
    write(target/"trial.json",result)
    print(row["id"],result["status"],[r["failure"] for r in receipts if r["failure"]],flush=True)
    return result


def run(original,out,workers,slots,bound=False):
    if bound and read(out.parent/"ledger.json")["accountStop"]:
        raise ValueError("The primary workload stopped for account access")
    if not bound and not read(out/"control-final"/"resume.json")["ok"]:
        raise ValueError("Require the supported Codex resume probe to pass")
    profiles=freeze(original,out,bound)
    locked=read(out/"inputs.json")
    frozen=out/"frozen"
    contract=(frozen/"contract.txt").read_text(encoding="utf8")
    docket=read(frozen/"schedule.json")
    protocol=dict(startedAt=now(),revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        model=MODEL,effort="low",flags=FLAGS,codexVersion=subprocess.check_output(["codex","--version"],text=True).strip(),
        arms=("B-prime",) if bound else ARMS,modelWorkers=workers,verificationSlots=slots,original=original.relative_to(ROOT).as_posix(),
        scripts={p.relative_to(ROOT).as_posix():sha(p) for p in HERE.glob("*.py")})
    write(out/"protocol.json",protocol)
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as agents, ThreadPoolExecutor(max_workers=slots) as builders:
        results=list(agents.map(lambda row:run_trial(original,out,row,profiles,locked,builders,contract),docket))
    verify_locks(original)
    for key,digest in locked["frozen"].items():
        if sha(out/key)!=digest:
            raise ValueError("Independent context or oracle changed during the study")
    write(out/"ledger.json",dict(rows=results,seconds=time.perf_counter()-start,accountStop=BLOCKED.is_set()))


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("original",type=Path)
    args.add_argument("output",type=Path)
    args.add_argument("--workers",type=int,default=6)
    args.add_argument("--slots",type=int,default=8)
    args.add_argument("--bound",action="store_true")
    cfg=args.parse_args()
    run(cfg.original.resolve(),cfg.output.resolve(),cfg.workers,cfg.slots,cfg.bound)
