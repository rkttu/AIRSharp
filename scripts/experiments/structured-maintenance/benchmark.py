"""Measure full AIR function drafting and authorized transactions at equal stage starts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import sys
import time

from prepare import ROOT, FEATURE, CONTRACT, TASKS, read, save
from quote import HOST, ORIGINAL, verify_host
sys.path.insert(0,str(ROOT/"scripts/experiments/library-economics"))
import run as enrollment
from protocol import FLAGS, MODEL
from air_edit import authorize, gate, get, locate, scope, transform
from air_policy import DEFAULT_AIR, PolicyError, digest, lower_expression, parse_json, require_keys


def roster():
    orders=(("full","structured","legacy"),("legacy","structured","full"),
            ("structured","full","legacy"),("legacy","full","structured"))
    return [dict(id=f"s{stage}-r{block}-{mode}",stage=stage,block=block,position=slot,mode=mode)
            for stage in range(1,5) for block,order in enumerate(orders,1)
            for slot,mode in enumerate([m for m in order if stage==1 or m!="legacy"],1)]


def render(node, alias=None):
    if alias and node["id"]==alias:
        return "$vip_rate"
    op=node["op"]
    if op=="const":
        return json.dumps(node["value"])
    if op=="arg":
        return node["parameter"]
    keys=("condition","then","else") if op=="if" else ("left","right")
    return "("+" ".join([op,*[render(node[k],alias) for k in keys]])+")"


def stage_fixture(base, stage):
    folder=base/f"stage-{stage}"
    src=(folder/"before.air.json").read_bytes()
    doc=parse_json(src)
    ask=read(folder/"proposal.json")["operations"][0]
    decl=next(fn for fn in doc["functions"] if fn["id"]==ask["function"])
    return folder,src,doc,ask,decl


def prompt(base, row, failure=None):
    stage,mode=row["stage"],row["mode"]
    folder,src,doc,ask,fn=stage_fixture(base,stage)
    shared=("AIR의 고정 함수 ABI를 유지하세요. i32, bool, add/sub/mul checked, eq/lt/le, "
            "if의 접두 S-expression만 사용합니다. if는 선택한 분기만 평가합니다. "
            "출력에는 설명, 도구 호출 또는 Markdown 울타리를 넣지 마세요.\n"
            f"함수 {fn['id']} 매개변수 {json.dumps(fn['parameters'],ensure_ascii=False)}, "
            f"반환 {fn['returns']}, 실패 {json.dumps(fn['failures'])}, 효과 [].\n"
            f"기존 함수 본문 {render(fn['body'])}\n변경 요구 {TASKS[stage-1][2]}\n")
    if mode=="full":
        action="대상 함수의 변경 후 전체 본문을 S-expression 하나로 작성합니다."
    elif mode=="legacy":
        action="승인된 기존 값 vip_rate=15의 변경만 기능 010 형식으로 쓰세요. 형식은 {\"set\":{\"vip_rate\":정수}}입니다."
    else:
        guides={
            1:'승인 대상 상수만 바꿉니다. 응답 형식 {"value":정수}.',
            2:'함수 최상위 if의 조건만 바꿉니다. 응답 형식 {"condition":"S-expression"}.',
            3:'쿠폰 선택 분기의 기존 then 식을 새 if의 else로 보존합니다. 응답 형식 {"condition":"S-expression","then":"S-expression"}.',
            4:'함수 시그니처를 유지하고 본문을 교체합니다. 응답 형식 {"body":"S-expression"}.',
        }
        action=guides[stage]
    return shared+action+"\n"+(f"직전 후보 실패 분류 {failure[:140]}\n" if failure else "")


def encode(text,fn,prefix,root_id=None):
    if not isinstance(text,str):
        raise PolicyError("EDIT1001","Expected an expression string.")
    node=lower_expression(text,{}, {p["id"] for p in fn["parameters"]},{})
    def rekey(current):
        current["id"]=prefix+"_"+current["id"]
        for label in ("left","right","condition","then","else"):
            if label in current:
                rekey(current[label])
    rekey(node)
    if root_id:
        node["id"]=root_id
    return node


def exec_old(command):
    run=subprocess.run([str(x) for x in command],cwd=ROOT,capture_output=True,encoding="utf8",timeout=90)
    if run.returncode:
        raise PolicyError("EDIT4001","The feature 010 editor rejected the candidate.")
    return json.loads(run.stdout)


def legacy_adapter(old,src,doc,ask,fn,response,path):
    contract=next(f for f in read(CONTRACT)["functions"] if f["id"]==fn["id"])
    approved=path/"legacy.contract.json"
    save(approved,dict(schemaVersion="0.1",moduleId="quote_pricing",functions=[contract]))
    policy=path/"legacy.policy.json"
    save(policy,dict(version=1,literals={"vip_rate":15},body=render(fn["body"],ask["node"])))
    auth=path/"legacy-authorization.json"
    save(auth,dict(baseSha256=digest(policy.read_bytes()),editable={"vip_rate":15}))
    patch=path/"legacy.patch.json"
    patch.write_text(response,encoding="utf8")
    tool=[sys.executable,"-B",ROOT/"scripts/air_policy.py"]
    flags=["--entry",fn["id"],"--contract",approved,"--contract-sha256",digest(approved.read_bytes())]
    updated=path/"legacy-updated.policy.json"
    result=exec_old([*tool,"apply",policy,*flags,"--authorization",auth,"--authorization-sha256",
        digest(auth.read_bytes()),"--patch",patch,"--out",updated])
    lowered=path/"legacy-updated.air.json"
    receipt=exec_old([*tool,"emit",updated,*flags,"--out",lowered])
    save(path/"feature-010-receipts.json",dict(apply=result,emit=receipt))
    return dict(op="ReplaceFunction",function=fn["id"],body=read(lowered)["functions"][0]["body"])


def candidate(base,row,response,path):
    folder,src,doc,ask,fn=stage_fixture(base,row["stage"])
    stage,mode=row["stage"],row["mode"]
    if mode=="legacy":
        operation=legacy_adapter(None,src,doc,ask,fn,response,path)
    elif mode=="full":
        operation=dict(op="ReplaceFunction",function=fn["id"],body=encode(response,fn,"full"))
    else:
        data=parse_json(response.encode("utf8"))
        selectors={key:ask[key] for key in scope(ask)}
        if stage==1:
            require_keys(data,("value",))
            operation=dict(selectors,value=data["value"])
        elif stage==2:
            require_keys(data,("condition",))
            node=get(doc,locate(doc,selectors))
            operation=dict(selectors,condition=encode(data["condition"],fn,"predicate",node["condition"]["id"]))
        elif stage==3:
            require_keys(data,("condition","then"))
            operation=dict(selectors,id="bench_branch",condition=encode(data["condition"],fn,"gate"),
                           then=encode(data["then"],fn,"arm"))
        else:
            require_keys(data,("body",))
            operation=dict(selectors,body=encode(data["body"],fn,"function"))
    selectors={key:operation[key] for key in scope(operation)}
    trusted=authorize(src,CONTRACT.read_bytes(),[selectors])
    if mode=="structured" and trusted!=read(folder/"authorization.json"):
        raise PolicyError("EDIT2001","The frozen structural approval changed.")
    request={"operations":[operation]}
    save(path/"trusted-authorization.json",trusted)
    save(path/"structured-proposal.json",request)
    target,approved=transform(src,CONTRACT.read_bytes(),request,trusted)
    air,contract=path/"candidate.air.json",path/"candidate.contract.json"
    save(air,target)
    contract.write_bytes(approved)
    return folder,air,contract


def verify(base,row,response,path):
    start=time.perf_counter()
    try:
        folder,air,contract=candidate(base,row,response,path)
        conformance=path/"conformance"
        proof=gate(DEFAULT_AIR,air,contract,folder/"function-cases.json",conformance)
        case_rows=proof["cases"]
        dll=conformance/"cil/module.dll"
        host=verify_host(read(folder/"host-cases.json"),dll,path)
        save(path/"quotedesk-results.json",host)
        matched=sum(row["passed"] for row in host)
        return dict(passed=matched==len(host),hostCases=len(host),hostMatches=matched,
                    isolatedCases=len(case_rows),seconds=time.perf_counter()-start,
                    **({} if matched==len(host) else {"failure":"QuoteDesk case mismatch"}))
    except (PolicyError,OSError,ValueError,KeyError,TypeError,RecursionError,RuntimeError,subprocess.TimeoutExpired) as e:
        return dict(passed=False,failure=f"{getattr(e,'code','EDIT4001')} {str(e)[:140]}",
                    hostCases=0,hostMatches=0,isolatedCases=0,seconds=time.perf_counter()-start)


def execute(base,row):
    history=[]
    failure=None
    for count in (1,2):
        if enrollment.BLOCKED.is_set():
            break
        folder=base/"trials"/row["id"]/f"try-{count}"
        answer,usage=enrollment.infer(folder,prompt(base,row,failure))
        if not answer or usage["exit"] or usage["unexpectedTools"] or usage["messages"]!=1:
            proof=dict(passed=False,failure="inference or response protocol",seconds=0,hostCases=0,
                       hostMatches=0,isolatedCases=0)
        else:
            proof=verify(base,row,answer,folder)
        failure=proof.get("failure")
        history.append(dict(number=count,inference=usage,verification=proof,
                            path=folder.relative_to(ROOT).as_posix(),promptBytes=(folder/"prompt.txt").stat().st_size,
                            responseBytes=len(answer.encode("utf8")) if answer else 0))
        save(folder/"verdict.json",proof)
        print(row["id"],count,"pass" if proof["passed"] else failure,flush=True)
        if proof["passed"]:
            break
    return dict(**row,attempts=history,passed=bool(history and history[-1]["verification"]["passed"]))


def freeze(base):
    cases=read(FEATURE/"fixtures/oracle-lock.json")
    dist=base/"benchmark-protocol.json"
    if dist.exists():
        raise ValueError("Use a new run directory.")
    files=[CONTRACT,FEATURE/"spec.md",ROOT/"scripts/air_edit.py",ROOT/"scripts/air_policy.py",
           Path(__file__).resolve(),Path(__file__).with_name("quote.py"),Path(__file__).with_name("prepare.py")]
    files += [DEFAULT_AIR,*DEFAULT_AIR.parent.glob("AIRSharp*.dll"),
              ROOT/"scripts/run-isolated.sh",ROOT/"scripts/run-wasm-isolated.sh"]
    files += list(HOST.glob("*.*"))
    files += [ORIGINAL/f"pricing/v{i}/compiled/module.dll" for i in (1,2)]
    for name,sha in cases.items():
        if digest((base/name).read_bytes())!=sha:
            raise ValueError("Previously protected oracle changed.")
        files.append(base/name)
    files+=list(base.glob("stage-*/before.air.json"))+list(base.glob("stage-*/proposal.json"))+list(base.glob("stage-*/authorization.json"))
    schedule=roster()
    for row in schedule:
        path=base/"prompt-lock"/f"{row['id']}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text(prompt(base,row),encoding="utf8",newline="\n")
        files.append(path)
    save(dist,dict(revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        frozenAt=datetime.now(UTC).isoformat(),model=MODEL,flags=FLAGS,schedule=schedule,
        locks={str(p.relative_to(ROOT).as_posix()):digest(p.read_bytes()) for p in files if p.is_file()}))


def confirm(frozen):
    for file,expected in frozen["locks"].items():
        if digest((ROOT/file).read_bytes())!=expected:
            raise ValueError(f"Frozen input changed: {file}")


def experiment(base):
    frozen=read(base/"benchmark-protocol.json")
    confirm(frozen)
    if (base/"trials").exists():
        raise ValueError("Each independent run needs an unused trial directory.")
    start=time.perf_counter()
    rows=[]
    schedule=frozen["schedule"]
    with ThreadPoolExecutor(max_workers=3) as executor:
        # Each stage is held at the same approved base. Keep paired blocks together.
        for stage in range(1,5):
            for repeat in range(1,5):
                group=[r for r in schedule if r["stage"]==stage and r["block"]==repeat]
                rows.extend(executor.map(lambda r: execute(base,r),group))
                save(base/"benchmark-checkpoint.json",rows)
    confirm(frozen)
    save(base/"benchmark-results.json",dict(model=MODEL,rows=rows,accountStop=enrollment.BLOCKED.is_set(),
                                          wallSeconds=time.perf_counter()-start))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=["freeze","run"])
    p.add_argument("output",type=Path)
    a=p.parse_args()
    base=a.output.resolve()
    if base==ROOT/"artifacts" or not base.is_relative_to(ROOT/"artifacts"):
        p.error("Use an output directory under artifacts.")
    (freeze if a.phase=="freeze" else experiment)(base)
