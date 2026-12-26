"""Registered direct rerun with nonempty declared scope and the original approval gate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal as D
import os
from pathlib import Path
import time

from protocol015 import FLOOR, ROOT, STEPS, now, read, sha, write
from baseline import verify_locks
from direct_study015 import (MODEL_RATES, PRICING, RESERVED_COHORT, RESERVED_COUNTER, RESERVED_RESPONSE,
                             Meter, transport_for, validate)
from gate015 import freeze
from study015 import decode
from surface import prepare

DOCS=ROOT/"docs/evidence/air-amortization015"
ORIGINAL=DOCS/"direct-api-plan.json"
RETEST=DOCS/"direct-scope-retest-plan.json"
OLD_LEDGER=DOCS/"direct-live-ledger.json"
FAILURE="n10-r2-cacheFalse"
SCOPE_RULE=(
    "각 명령의 select는 승인 계약에서 해당 명령의 적용과 검증을 받는 직접 소비자 집합입니다. "
    "승인 범위 전부를 선언할 때는 callers를, ID를 명시할 때는 비어 있지 않은 정확한 범위 목록을 제출합니다. "
    "floor-guard처럼 호출 인수 추가가 없는 변경도 기존 소비자의 동작에 영향을 주므로 그 명령의 select도 같은 승인 범위를 선언합니다. "
    "forward의 빈 목록은 추가 인수가 없다는 뜻으로만 사용합니다."
)
PARAPHRASES=(
    "두 번째 floor-guard 변경입니다. 최초 개정의 5라펜 반올림은 지역 수수료가 포함된 반올림 전 합계가 200라펜 이상인 "
    "신규 CHF 현금 견적에 적용합니다. 200라펜에 못 미치는 합계, 카드 결제 및 기존 발행분은 정확한 금액을 반환합니다. "
    "이미 바꾼 호출은 이 단계에서 그대로 둡니다. 네 인수와 공개 서명, 출력 관계는 유지합니다.",
    "두 번째 floor-guard 변경입니다. 기존 발행 견적과 카드 결제에는 늘 정확한 금액을 제공합니다. "
    "신규 CHF 현금도 지역 수수료를 더한 반올림 전 금액이 200라펜보다 작으면 정확한 금액을 냅니다. "
    "그 밖의 신규 CHF 현금에는 첫 단계의 5라펜 계산을 유지합니다. 새 인수나 호출 위치는 추가하지 않으며 공개 서명은 유지합니다."
)


def improve(payload):
    result=deepcopy(payload)
    assignment=result["text"]["format"]["schema"]["properties"]["commands"]["items"]["properties"]["select"]
    array,=[variant for variant in assignment["anyOf"] if variant["type"]=="array"]
    if "minItems" in array:
        raise ValueError("The historical request shape has already changed")
    array["minItems"]=1
    result["input"][0]["content"][0]["text"]+="\n"+SCOPE_RULE
    return result


def build_plan():
    old=read(ORIGINAL)
    jobs=[row for row in old if row["treatment"]=="batched-work"]
    failed,=[row for row in jobs if row["id"]==FAILURE]
    main=[dict(row,cohort="main",attemptLimit=2,payload=improve(row["payload"])) for row in jobs]
    probes=[]
    for repeat,types in ((1,("old","fixed","variant")),(2,("variant","fixed","old"))):
        for kind in types:
            payload=deepcopy(failed["payload"]) if kind=="old" else improve(failed["payload"])
            if kind=="variant":
                original=payload["input"][-1]["content"]
                if original.count(FLOOR)!=1:
                    raise ValueError("The registered second task is unrecognizable")
                payload["input"][-1]["content"]=original.replace(FLOOR,PARAPHRASES[repeat-1])
            probes.append(dict(failed,id=f"probe-{kind}-{repeat}",cohort=f"probe-{kind}",
                               attemptLimit=1,payload=payload))
    rows=main+probes
    assert len(jobs)==12 and len(probes)==6 and sum(r["attemptLimit"] for r in rows)==30
    return rows


def replay(original,artifact):
    lock=verify_locks(original)
    policy,scope,_=prepare(original,"Rhone",lock["index"])
    if len(scope)!=10:
        raise ValueError("The failed request does not resolve to its registered authorized scope")
    evidence=[]
    for attempt in (1,2):
        folder=artifact/"trials"/FAILURE/f"attempt-{attempt}"
        raw=(folder/"response.txt").read_text(encoding="utf8")
        expected=read(folder/"validation.json")
        details={}
        try:
            decode(raw,STEPS,scope,details)
        except ValueError as error:
            if str(error)!="scope" or details["missing"]!=expected["missing"] or details["extra"]!=expected["extra"]:
                raise
        else:
            raise AssertionError("An unchanged empty scope unexpectedly applied")
        assert len(expected["stages"])==0 and not expected["ok"]
        evidence.append(dict(attempt=attempt,sha256=sha(folder/"response.txt"),gate="scope",**details))
    assert evidence[0]["sha256"]==evidence[1]["sha256"]
    return dict(request=FAILURE,policy=policy["policy"],evidence=evidence)


def run(original,out,old_artifact,transport):
    if not out.is_relative_to(ROOT/"artifacts") or out.is_relative_to(original) or out.is_relative_to(old_artifact):
        raise ValueError("Use a fresh artifact directory outside the preserved data")
    jobs=read(RETEST)
    if jobs!=build_plan():
        raise ValueError("The request differs from the registered retest")
    previous=read(OLD_LEDGER)
    previous_spend=D(previous["observedEstimateUSD"])
    previous_reserved=D(previous["reservedUSD"])
    limit=D("15")
    if previous_reserved<previous_spend or previous_reserved+RESERVED_COHORT>limit:
        raise ValueError("The cumulative authorization would be exceeded")
    replayed=replay(original,old_artifact)
    out.mkdir(parents=True)
    profiles=freeze(original,out)
    locked=read(out/"inputs.json")
    if locked["frozen"]!=read(DOCS/"inputs.json")["frozen"]:
        raise ValueError("The independent oracle differs from the original study")
    write(out/"protocol.json",dict(startedAt=now(),source=PRICING,ratesUSDPerMillion=MODEL_RATES,approvedUSD=str(limit),
          previousEstimateUSD=str(previous_spend),previousReservedUSD=str(previous_reserved),
          newReserveUSD=str(RESERVED_COHORT),combinedCeilingUSD=str(previous_reserved+RESERVED_COHORT),
          preregistrationSha256=sha(RETEST),historicalPlanSha256=sha(ORIGINAL),replay=replayed))
    meter=Meter(out,transport)
    results=[dict(job={k:v for k,v in row.items() if k!="payload"},attempts=[]) for row in jobs]
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=8) as builders,ThreadPoolExecutor(max_workers=2) as validators:
        pending=[]
        for row,item in zip(jobs,results,strict=True):
            if meter.halt:
                break
            api=meter.send(row,1)
            proof=validators.submit(validate,original,out,row,api,profiles,locked["index"],builders)
            pending.append((item,row,api,proof))
        for item,row,api,proof in pending:
            first=proof.result()
            item["attempts"].append(dict(api=api,validation=first))
            if row["attemptLimit"]==2 and not first["ok"] and not meter.halt:
                again=meter.send(row,2)
                final=validate(original,out,row,again,profiles,locked["index"],builders)
                item["attempts"].append(dict(api=again,validation=final))
    verify_locks(original)
    for name,digest in locked["frozen"].items():
        if sha(out/name)!=digest:
            raise ValueError("The independent scope retest fixture changed")
    reserve=meter.count*RESERVED_COUNTER+meter.generated*RESERVED_RESPONSE
    write(out/"ledger.json",dict(rows=results,halt=meter.halt,countRequests=meter.count,responseRequests=meter.generated,
          observedEstimateUSD=str(meter.estimated),reservedUSD=str(reserve),
          cumulativeEstimateUSD=str(previous_spend+meter.estimated),cumulativeReserveUSD=str(previous_reserved+reserve),
          seconds=time.perf_counter()-start))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path,nargs="?")
    parser.add_argument("old_artifact",type=Path,nargs="?")
    parser.add_argument("output",type=Path,nargs="?")
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--approved",action="store_true")
    args=parser.parse_args()
    if args.plan:
        if args.plan.exists():
            parser.error("Use a new registration path")
        write(args.plan,build_plan())
    else:
        key=os.environ.pop("OPENAI_API_KEY",None)
        if not args.approved or not key or not all((args.original,args.old_artifact,args.output)):
            parser.error("Require approved execution with a project key and three local paths")
        run(args.original.resolve(),args.output.resolve(),args.old_artifact.resolve(),transport_for(key))
