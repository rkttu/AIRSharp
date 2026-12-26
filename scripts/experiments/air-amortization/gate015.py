"""Freeze the second policy oracle and apply it to the actual approved first state."""
from decimal import Decimal, ROUND_HALF_UP
import time

from protocol015 import BOUND_SCHEMA, CONTRACT, ROOT, SCHEMA, bound_contract, sequence, read, sha, write
from baseline import unchanged, verify_locks
from fixture import POLICIES
from runtime import build_and_check
from study import GATE, score
from surface import prepare
from air_policy import lower_expression
import air_edit


def oracle2(v, fee):
    tens,digit,cash,issued=v
    exact=(tens+fee)*10+digit
    if cash and not issued and exact>=200:
        exact=int((Decimal(exact)/5).quantize(Decimal(1),rounding=ROUND_HALF_UP))*5
    return {"value":exact} if exact<=2147483647 else {"failure":"overflow"}


def freeze(original,out,bound=False):
    original_lock=verify_locks(original)
    committed=read(ROOT/"docs/evidence/maintenance-fanout013/input-manifest.json")
    if original_lock["inputs"]!=committed["inputs"] or original_lock["index"]!=committed["index"]:
        raise ValueError("013 input lock is not the committed contract")
    baselines=read(original/"baseline.json")
    assert baselines["modules"]==baselines["passed"]==240
    for entry,stamp in baselines["images"].items():
        if sha(original/"baseline"/entry/"candidate.dll")!=stamp:
            raise ValueError("013 baseline DLL changed")
    out.mkdir(parents=True,exist_ok=True)
    target=out/"frozen"
    target.mkdir()
    profiles=read(original/"hidden-targets.json")
    for item in profiles["profiles"]:
        if item["policy"]=="dune":
            continue
        id_,fee=item["id"],item["surcharge"]
        before=read(original/"oracle"/"after"/f"{id_}.json")
        archive=[r for r in before if "issuedId" in r]
        regular=[dict(r,expected=oracle2(r["args"],fee)) for r in before if "issuedId" not in r]
        boundary=[dict(method=method,args=[tens-fee,digit,cash,issued],
                    expected=oracle2([tens-fee,digit,cash,issued],fee)) for method in ("QuoteFinal","StatementTotal")
                    for tens,digit in ((19,9),(20,1))
                    for cash in (False,True) for issued in (False,True)]
        write(target/"oracle"/f"{id_}.json",regular+boundary+archive)
    (target/"contract.txt").write_text(bound_contract() if bound else CONTRACT,encoding="utf8",newline="\n")
    write(target/"schema.json",BOUND_SCHEMA if bound else SCHEMA)
    rows=sequence()
    write(target/"schedule.json",[dict(r,boundScope=True) for r in rows if r["arm"]=="B"] if bound else rows)
    write(out/"inputs.json",dict(originalInputsSha256=sha(original/"inputs.json"),
          originalBaselineSha256=sha(original/"baseline.json"),index=original_lock["index"],
          compiledOriginal=len(baselines["images"]),frozen={p.relative_to(out).as_posix():sha(p)
              for p in sorted(target.rglob("*")) if p.is_file()}))
    return profiles


def stage1(original,row,profiles,key,scope,command,stage,compilers,receipt):
    mode=dict(row,mode="index")
    score(original,mode,profiles,stage,key,command["implementation"],command["forward"],command["select"],
          scope,compilers,receipt)


def stage2(original,out,row,profiles,key,scope,command,previous,stage,compilers,receipt):
    expression=lower_expression(command["implementation"],{},{"tens","digit","cash","issued"},{})
    wait=time.perf_counter()
    with GATE:
        receipt["queueSeconds"]=time.perf_counter()-wait
        start=time.perf_counter()

        def run(id_):
            prior=previous/"modules"/id_/"candidate.air.json"
            candidate=stage/"modules"/id_/"candidate.air.json"
            contract=original/"contracts"/"after"/f"{id_}.json"
            case=read(out/"frozen"/"oracle"/f"{id_}.json")
            try:
                source=prior.read_bytes()
                signature=contract.read_bytes()
                change=dict(op="ReplaceFunction",function=key)
                approved=air_edit.authorize(source,signature,[change])
                updated,after=air_edit.transform(source,signature,
                      {"operations":[dict(change,body=expression)]},approved)
                if after!=signature or updated["functions"][:-1]!=read(prior)["functions"][:-1]:
                    raise ValueError("The second change modified a non-policy function")
                write(candidate,updated)
                write(candidate.parent/"approved-edit.json",approved)
                result=build_and_check("air",candidate,contract,case,candidate.parent/"candidate.dll")
                expected_history=[r["expected"] for r in case[-3:]]
                actual=result.get("isolation",{}).get("actual",[])
                proof=dict(**result,historyOk=actual[-3:]==expected_history,id=id_)
                write(candidate.parent/"verification.json",proof)
                return dict(id=id_,ok=proof["ok"] and proof["historyOk"],dllSha256=proof.get("dllSha256"),
                            matched=proof.get("isolation",{}).get("matched",0),
                            compileSeconds=proof["build"]["seconds"],isolatedSeconds=proof.get("isolation",{}).get("call",{}).get("seconds",0),
                            archived=3 if proof["historyOk"] else 0)
            except (OSError,ValueError,KeyError,TypeError) as e:
                return dict(id=id_,ok=False,error=str(e)[:180])

        modules=list(compilers.map(run,scope))
        receipt.update(verificationWallSeconds=time.perf_counter()-start,
            compiled=sum(bool(m.get("dllSha256")) for m in modules),approved=sum(m["ok"] for m in modules),
            changedMatched=sum(m.get("matched",0) for m in modules),archived=sum(m.get("archived",0) for m in modules),
            compileSeconds=sum(m.get("compileSeconds",0) for m in modules),
            isolationSeconds=sum(m.get("isolatedSeconds",0) for m in modules))
        write(stage/"module-results.json",modules)
        if not all(m["ok"] for m in modules):
            raise ValueError("The final state failed the 200-raphen or issued oracle")
        distinct=[next(p["id"] for p in profiles["profiles"] if p["policy"]==other)
                  for other,_,_ in POLICIES if other!=key]
        replays=list(compilers.map(lambda id_:unchanged(original,"air",id_),distinct))
        write(stage/"regressions.json",replays)
        receipt["regressionMatched"]=sum(r["matched"] for r in replays)
        if not all(r["ok"] for r in replays):
            raise ValueError("Unaffected baseline replay failed")
        receipt.update(directChanged=len(scope),indirectAffected=len(scope))
