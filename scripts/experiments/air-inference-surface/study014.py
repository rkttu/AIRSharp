"""Run three independent edit surfaces against the exact 013 acceptance gate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import time

from common import BLOCKED, HERE, MODEL, ROOT, now, read, rg_path, sha, write
from codex_exec import BOUND_SCHEMA, SCHEMA, ask, flags
from baseline import verify_locks
from air_policy import parse_json
from study import GRAMMAR, RULE, score
from surface import prepare
from workspace import lookup, validate_response

ARMS={"cs":"A","air":"B","index":"C"}
INSTRUCTIONS = (
    '하나의 JSON 명령을 제출합니다. policy는 실제 정책 ID, implementation은 새 반환 식, '
    'forward는 기존 두 인수 뒤에 전달할 불리언 이름 배열, select는 직접 호출자 전체를 일괄 변경하는 "callers" '
    '또는 소비 모듈 ID 배열입니다. 선택한 정책과 호출 위치만 바꿉니다.'
)


def user_prompt(mode,label,note,context=None,host_bound=False):
    general=mode!="index"
    syntax=GRAMMAR["cs" if mode=="cs" else "air"]
    requirement=RULE.format(label=label)
    if general:
        form="C# 코드" if mode=="cs" else "AIR JSON"
        instructions=(
            f'실제 {form} 사본에서 quote_reader의 search(folder, literal)와 read(path)를 사용합니다. '
            f'policies에서 "{label}"을 찾고, 찾은 실제 정책 ID나 개별 언어의 호출 기호로 consumers의 직접 참조를 검색합니다. '
            '검색은 대소문자를 구분합니다. 폴더는 policies 또는 consumers이며 정책 ID는 파일명에서 확장자를 뺀 값입니다.'
        )
    else:
        instructions="아래 조회 결과에 근거해 JSON 명령을 생성합니다."
    format_=INSTRUCTIONS
    if host_bound:
        format_=format_.replace("policy는 실제 정책 ID, ","")
        instructions+=" 정책 선택은 로컬 도구가 고정합니다. 답에는 정책 ID를 넣지 않습니다."
    base=requirement+"\n"+instructions+"\n"+syntax+"\n"+format_+note
    visible=json.dumps(context,ensure_ascii=False,separators=(",",":")) if context else ""
    return base+("\n"+visible if visible else ""),dict(commonRequirementBytes=len(requirement.encode()),
              instructionBytes=len(base.encode())-len(requirement.encode()),contextBytes=len(visible.encode()))


def request_surface(original,row,step,stamp,note,receipt):
    mode,label=row["mode"],row["label"]
    general=mode!="index"
    host_bound=row.get("hostBound",False)
    context,callers,local=None,None,None
    if not general:
        context,callers,local=prepare(original,label,stamp)
        write(step/"context.json",context)
        receipt["contextPreparationSeconds"]=local["seconds"]
    presented={key:val for key,val in context.items() if key!="policy"} if host_bound else context
    prompt,byte_stats=user_prompt(mode,label,note,presented,host_bound)
    receipt.update(byte_stats,toolResponseBytes=byte_stats["contextBytes"])
    receipt["step"]="inference"
    schema=BOUND_SCHEMA if host_bound else SCHEMA
    text,meta,tools=ask(step/"codex",prompt,False,original/"source"/mode if general else None,mcp=general,schema=schema)
    receipt["inferences"].append(meta)
    receipt["nativeTools"]=meta["toolCalls"]
    receipt["nativeOutputBytes"]=meta["toolOutputBytes"]
    receipt["nativeToolSeconds"]=meta["toolSeconds"]
    if (meta["exit"]!=0 or meta["completedTurns"]!=1 or not meta["threadId"] or not meta["sourceUnchanged"]
            or text is None or len(text.encode())>16000):
        raise ValueError("One isolated complete approved inference was required")
    proposal=parse_json(text.strip().encode())
    if type(proposal) is not dict or set(proposal)!=set(schema["required"]):
        raise ValueError("Incomplete structured editing command")
    receipt["step"]="retrieval"
    if general:
        if any(t["kind"] not in ("mcp_tool_call","tool_search") for t in tools):
            raise ValueError("Unexpected tool in the read-only surface")
        native=[t for t in tools if t["kind"]=="mcp_tool_call" and t["exit"]==0]
        key=proposal["policy"]
        if not isinstance(key,str) or not key or not any(key.lower() in t["output"].lower() for t in native):
            raise ValueError("The policy lacks evidence in the native search output")
        if not any(t["arguments"].get("folder")=="consumers" and t["output"]!="[]" for t in native):
            raise ValueError("The native search did not inspect caller sources")
        view,callers,retrieval=lookup(original,mode,dict(find=label,detail="summary"),label,stamp,rg_path())
        policy=view["policy"]
        local=dict(seconds=retrieval["seconds"],sourceBytes=retrieval["fileBytes"],indexBytes=0,
                   readPaths=retrieval["reads"],commands=retrieval["commands"])
    else:
        if tools:
            raise ValueError("The specialized inference must emit only its edit")
        policy=context["policy"]
    receipt["retrieval"]=dict(totalSeconds=local["seconds"],searchSeconds=local["seconds"],
                closure=len(callers),sourceBytes=local["sourceBytes"],contractBytes=0,indexBytes=local["indexBytes"],
                **({"searchCommand":local["commands"]} if general else {}))
    write(step/"scope-resolution.json",dict(policy=policy,callers=callers,reads=local))
    if not host_bound and policy!=proposal.pop("policy"):
        raise ValueError("The proposed policy identity is outside the approved change")
    receipt["step"]="apply"
    expr,forward,selection=validate_response(proposal,mode)
    write(step/"proposed-edit.json",dict(policy=policy,**proposal))
    return policy,callers,expr,forward,selection


def trial(original,output,row,stamp,record,compilers):
    path=output/"trials"/row["id"]
    path.mkdir(parents=True)
    started=now()
    start=time.perf_counter()
    attempts=[]
    for number in (1,2):
        if BLOCKED.is_set():
            break
        step=path/f"attempt-{number}"
        step.mkdir()
        attempt_start=time.perf_counter()
        receipt=dict(number=number,step="context",status="failed",inferences=[])
        note=f'\n직전 제안은 {attempts[-1]["step"]} 단계 검사에서 실패했습니다.' if attempts else ""
        try:
            key,callers,expression,forward,selection=request_surface(original,row,step,stamp,note,receipt)
            receipt["step"]="acceptance"
            score(original,row,record,step,key,expression,forward,selection,callers,compilers,receipt)
            receipt.update(status="passed",step="passed")
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as error:
            receipt["message"]=str(error)[:220]
        receipt["seconds"]=time.perf_counter()-attempt_start
        attempts.append(receipt)
        write(step/"receipt.json",receipt)
        if receipt["status"]=="passed":
            break
    raw=time.perf_counter()-start
    queue=sum(a.get("queueSeconds",0) for a in attempts)
    result=dict(**row,arm="C-prime" if row.get("hostBound") else ARMS[row["mode"]],
                startedAt=started,seconds=raw-queue,secondsWithQueue=raw,
                queueSeconds=queue,attempts=attempts,status=attempts[-1]["status"] if attempts else "not-run")
    print(result["id"],result["status"],[(a["step"],a.get("message")) for a in attempts],flush=True)
    write(path/"trial.json",result)
    return result


def study(original,output,workers,batch,host_bound=False):
    manifest=verify_locks(original)
    canonical=ROOT/"docs/evidence/maintenance-fanout013/input-manifest.json"
    reference=read(canonical)
    if manifest["inputs"]!=reference["inputs"] or manifest["index"]!=reference["index"]:
        raise ValueError("The corpus no longer matches the committed feature 013 lock")
    baseline=read(original/"baseline.json")
    if baseline["modules"]!=baseline["passed"]:
        raise ValueError("Feature 013 baseline has not passed")
    for entry,stamp in baseline["images"].items():
        if sha(original/"baseline"/entry/"candidate.dll")!=stamp:
            raise ValueError("A feature 013 baseline DLL has changed")
    if (output/"protocol.json").exists():
        raise ValueError("Require a fresh protocol")
    if host_bound:
        if read(output.parent/"ledger.json")["accountStop"]:
            raise ValueError("The primary study stopped for account access")
    elif not read(output/"control-readonly"/"native-probe.json")["ok"]:
        raise ValueError("Require a passing MCP discovery probe")
    prepare_start=time.perf_counter()
    scenario=read(original/"schedule.json")
    if host_bound:
        scenario=[dict(row,hostBound=True) for row in scenario if row["mode"]=="index"]
    record=read(original/"hidden-targets.json")
    prep=time.perf_counter()-prepare_start
    protocol=dict(revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        model=MODEL,reasoningEffort="low",startedAt=now(),source=str(original.relative_to(ROOT)),
        baselineSha256=sha(original/"baseline.json"),inputSha256=sha(original/"inputs.json"),
        tools={f.relative_to(ROOT).as_posix():sha(f) for f in sorted(HERE.glob("*.py"))},
        flags={mode:flags(False) for mode in ARMS},readOnlyMcp=dict(cs=not host_bound,air=not host_bound,index=False),
        hostBound=host_bound,
        workers=workers,verificationSlots=batch,
        reusedIndexPreparationSeconds=manifest["sizes"]["seconds"],loadScheduleSeconds=prep,
        codexVersion=subprocess.check_output(["codex","--version"],text=True).strip())
    write(output/"protocol.json",protocol)
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=batch) as compilers, ThreadPoolExecutor(max_workers=workers) as agents:
        rows=list(agents.map(lambda row:trial(original,output,row,manifest["index"],record,compilers),scenario))
    verify_locks(original)
    write(output/"ledger.json",dict(rows=rows,seconds=time.perf_counter()-start,accountStop=BLOCKED.is_set()))


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("original",type=Path)
    args.add_argument("output",type=Path)
    args.add_argument("--workers",type=int,default=3)
    args.add_argument("--compilers",type=int,default=6)
    args.add_argument("--host-bound",action="store_true")
    cfg=args.parse_args()
    out=cfg.output.resolve()
    if not out.is_relative_to(ROOT/"artifacts") or out==cfg.original.resolve():
        args.error("Use separate experiment artifacts.")
    study(cfg.original.resolve(),out,cfg.workers,cfg.compilers,cfg.host_bound)
