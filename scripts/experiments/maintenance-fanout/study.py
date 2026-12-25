"""Run the frozen scope study with real Codex discovery, edits and guarded execution."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from threading import Lock
import time

from fixture import HERE, POLICIES, ROOT, read, sha, write
from baseline import checked_module, unchanged, verify_locks
from experiment import BLOCKED, FLAGS, MODEL, model_json, now, rg_path
from workspace import lookup, validate_response

RULE = (
    "QuoteDesk에서 {label} 정책의 신규 CHF 현금 견적만 5라펜 단위로 반올림합니다. "
    "기존 발행본과 카드 결제는 (tens * 10) + digit 금액을 그대로 사용합니다. "
    "tens는 지역 수수료까지 더한 10라펜 단위, digit은 0~9입니다. "
    "신규 현금에서 digit 0~2는 아래 10 단위, 3~7은 가운데 5 단위, 8~9는 다음 10 단위입니다. "
    "signed i32 checked를 유지합니다. 선택한 정책의 내부 함수에 bool cash, bool issued를 이 순서로 추가하고 "
    "실제 모든 직접 소비자가 기존 두 인수에 해당 인수를 전달하게 합니다. 다른 정책, 지역 수수료, 출력 모듈과 공개 서명을 유지합니다."
)
VIEWS = {
    "cs":"C# grep 기반 역검색은 계약 이름과 소비자의 실제 호출을 찾습니다.",
    "air":"AIR grep 기반 역검색은 계약 이름과 소비자의 실제 호출을 찾습니다.",
    "index":"AIR 의존성 인덱스 역검색은 계약 이름과 소비자의 실제 호출을 찾습니다.",
}
GRAMMAR = {
    "cs":"implementation에는 C# 반환 식만 씁니다. 산술 연산 +, -, *, 조건 연산자와 비교, checked, 논리 연산을 쓸 수 있습니다.",
    "air":"implementation에는 접두 식을 씁니다. (add a b), (sub a b), (mul a b), (lt a b), (le a b), "
          "(eq a b), (if p a b)를 쓸 수 있습니다. 산술은 checked입니다.",
}
GATE=Lock()


def discovery(mode,label,note):
    return (RULE.format(label=label)+"\n"+VIEWS[mode]+
            f' 도구 입력 JSON 객체 하나만 반환하세요. find는 계약 이름 "{label}"을 그대로 넣습니다. '
            'detail은 "summary" 또는 "list"입니다. summary는 예와 일치 개수를, list는 거기에 소스 ID 목록을 더합니다.'
            +note)


def editing(mode,label,note,context):
    syntax=GRAMMAR["cs" if mode=="cs" else "air"]
    return (RULE.format(label=label)+"\n"+syntax+
            ' 변수는 tens, digit, cash, issued입니다. JSON 객체 하나를 반환합니다. '
            '키는 implementation(식), forward(기존 두 인수 뒤에 넣을 불리언 변수명 배열), select입니다. '
            'select는 조회한 직접 호출자 전부에 일괄 적용하는 "callers" 또는 특정 소비자 모듈 ID 배열입니다. '
            '호출 치환은 기존 두 인수와 수수료, 출력 모듈 소스를 보존합니다.'+note+"\n도구 응답\n"+context)


def score(base,row,record,attempt,key,expr,forward,selection,callers,compilers,receipt):
    expected={m["id"]:m for m in record["profiles"] if m["label"]==row["label"]}
    chosen=set(callers if selection=="callers" else selection)
    missing,extra=sorted(set(expected)-chosen),sorted(chosen-set(expected))
    receipt.update(requestedDirect=len(chosen),missing=missing,overEdited=extra)
    if missing or extra or len(expected)!=row["scale"] or key!=next(iter(expected.values()))["policy"]:
        receipt["step"]="scope"
        raise ValueError("Caller selection did not match the independently frozen scope")
    wait=time.perf_counter()
    with GATE:
        receipt["queueSeconds"]=time.perf_counter()-wait
        start=time.perf_counter()

        def run(id_):
            try:
                outcome=checked_module(base,row["mode"],id_,key,attempt/"modules"/id_,expr,forward)
            except (OSError, ValueError, KeyError, TypeError) as error:
                return dict(profile=id_,ok=False,linkError=str(error)[:250])
            isolation=outcome.get("isolation",{})
            archived=read(base/"issued"/f"{id_}.json")
            historical=isolation.get("actual",[])[-len(archived):] if isolation else []
            return dict(profile=id_,ok=outcome["ok"],linkSeconds=outcome["linkSeconds"],
                        compileSeconds=outcome["build"]["seconds"],dllSha256=outcome.get("dllSha256"),
                        isolatedSeconds=isolation.get("call",{}).get("seconds",0),matched=isolation.get("matched",0),
                        archived=len(archived) if historical==[{"value":q["storedTotal"]} for q in archived] else 0)

        report=list(compilers.map(run,sorted(chosen)))
        receipt["verificationWallSeconds"]=time.perf_counter()-start
        receipt.update(compiled=sum(bool(r.get("dllSha256")) for r in report),
                       approved=sum(r["ok"] for r in report),changedMatched=sum(r.get("matched",0) for r in report),
                       compileSeconds=sum(r.get("compileSeconds",0) for r in report),
                       linkSeconds=sum(r.get("linkSeconds",0) for r in report),
                       isolationSeconds=sum(r.get("isolatedSeconds",0) for r in report),
                       archived=sum(r.get("archived",0) for r in report))
        write(attempt/"module-results.json",report)
        if not all(r["ok"] and r["archived"]==3 for r in report):
            raise ValueError("Changed modules failed validation or historical quote replay")
        receipt["step"]="regression"
        lang="cs" if row["mode"]=="cs" else "air"
        unchanged_profiles=[next(p for p in record["profiles"] if p["policy"]==other)["id"]
                            for other,_,_ in POLICIES if other!=key]
        tests=list(compilers.map(lambda id_:unchanged(base,lang,id_),unchanged_profiles))
        write(attempt/"regressions.json",dict(profiles=unchanged_profiles,tests=tests))
        receipt["regressionMatched"]=sum(r["matched"] for r in tests)
        receipt["regressionSeconds"]=sum(r["call"]["seconds"] for r in tests)
        if not all(r["ok"] for r in tests):
            raise ValueError("An unaffected baseline profile changed")
        receipt.update(policyEdits=1,directChanged=len(chosen),indirectAffected=len(chosen))


def trial(base,row,manifest,record,compilers):
    branch=base/"trials"/row["id"]
    branch.mkdir(parents=True)
    started=now()
    wall=time.perf_counter()
    attempts=[]
    for n in (1,2):
        if BLOCKED.is_set():
            break
        step=branch/f"attempt-{n}"
        step.mkdir()
        start=time.perf_counter()
        receipt=dict(number=n,step="discovery",status="failed",inferences=[])
        note=f'\n직전 시도가 {attempts[-1]["step"]} 단계에서 실패했습니다.' if attempts else ""
        mode,label=row["mode"],row["label"]
        try:
            query=discovery(mode,label,note)
            common=len(RULE.format(label=label).encode())
            receipt.update(commonRequirementBytes=common,discoveryInstructionBytes=len(query.encode())-common)
            request=model_json(step/"discovery",query,receipt["inferences"])
            receipt["step"]="retrieval"
            view,callers,reads=lookup(base,mode,request,label,manifest["index"],rg_path())
            context=json.dumps(view,ensure_ascii=False,separators=(",",":"))
            (step/"tool-response.txt").write_text(context,encoding="utf8",newline="\n")
            # Record exact discovered scope for audit; only requested detail is sent to the model.
            write(step/"discovered.json",callers)
            receipt.update(retrieval=dict(**reads,totalSeconds=reads["seconds"],sourceBytes=reads["fileBytes"],
                contractBytes=0,searchSeconds=reads["lookupSeconds"],closure=view["directCount"],
                **({"searchCommand":reads["commands"]} if reads["commands"] else {})),
                toolResponseBytes=len(context.encode()))
            question=editing(mode,label,note,context)
            receipt["editingInstructionBytes"]=len(question.encode())-common-len(context.encode())
            receipt["step"]="editing"
            value=model_json(step/"editing",question,receipt["inferences"])
            receipt["step"]="apply"
            expr,forward,selection=validate_response(value,mode)
            receipt["step"]="acceptance"
            score(base,row,record,step,view["policy"],expr,forward,selection,callers,compilers,receipt)
            receipt.update(step="passed",status="passed")
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as error:
            receipt["message"]=str(error)[:250]
        receipt["seconds"]=time.perf_counter()-start
        attempts.append(receipt)
        write(step/"receipt.json",receipt)
        if receipt["status"]=="passed":
            break
    raw=time.perf_counter()-wall
    queue=sum(a.get("queueSeconds",0) for a in attempts)
    result=dict(**row,startedAt=started,seconds=raw-queue,secondsWithQueue=raw,queueSeconds=queue,
                attempts=attempts,status=attempts[-1]["status"] if attempts else "not-run")
    write(branch/"trial.json",result)
    print(row["id"],result["status"],[(a["step"],a.get("message","")) for a in attempts],flush=True)
    return result


def run(base,workers,batch):
    manifest=verify_locks(base)
    prior=read(base/"baseline.json")
    if prior["modules"]!=prior["passed"]:
        raise ValueError("Incomplete fixed workspace baseline")
    if (base/"trials").exists():
        raise ValueError("Use a new workspace for new inference")
    modes=[["codex","--version"],["dotnet","--version"],[rg_path(),"--version"],
           ["wsl.exe","-d","Ubuntu","--exec","uname","-r"]]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    write(base/"protocol.json",dict(revision=revision,model=MODEL,flags=FLAGS,startedAt=now(),
          software=[subprocess.check_output(m,text=True,timeout=20).strip() for m in modes],
          workers=workers,compilers=batch,scripts={str(p.relative_to(ROOT)):sha(p) for p in HERE.glob("*.py")}))
    start=time.perf_counter()
    record=read(base/"hidden-targets.json")
    with ThreadPoolExecutor(max_workers=batch) as compilers, ThreadPoolExecutor(max_workers=workers) as agents:
        rows=list(agents.map(lambda row:trial(base,row,manifest,record,compilers),read(base/"schedule.json")))
    verify_locks(base)
    write(base/"ledger.json",dict(rows=rows,seconds=time.perf_counter()-start,accountStop=BLOCKED.is_set()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("--workers",type=int,default=3)
    parser.add_argument("--compilers",type=int,default=6)
    args=parser.parse_args()
    run(args.base.resolve(),args.workers,args.compilers)
