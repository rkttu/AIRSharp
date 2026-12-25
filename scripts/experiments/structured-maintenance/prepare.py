"""Freeze QuoteDesk pricing cases and apply the four independently approved edits."""
import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"scripts"))
from air_edit import authorize, locate, get, CHILD_SLOTS
from air_policy import digest, json_bytes, DEFAULT_AIR
from subprocess import run

FEATURE=ROOT/"specs/011-structured-air-maintenance"
BASE=FEATURE/"fixtures/baseline.air.json"
CONTRACT=FEATURE/"fixtures/baseline.contract.json"
ORIGINAL=ROOT/"artifacts/quote-app-009"
SAMPLE_PATH=ROOT/"specs/009-quote-app-study/oracle.json"
TASKS=[
    ("SetConstant","rate","VIP(tier=2) 할인율을 15에서 18로 변경합니다. 다른 등급은 유지합니다."),
    ("ReplaceCondition","shipping","쿠폰 적용 후 금액이 120000원 미만일 때만 배송비를 부과합니다. 배송비 액수는 유지합니다."),
    ("InsertBranch","coupon","쿠폰이 선택되었고 등급 할인 후 금액이 100000원 이상이면 5000원을 공제하는 분기를 추가합니다. 그 밖에는 기존 쿠폰 처리를 유지합니다."),
    ("ReplaceFunction","vat_numerator","배송비는 과세 금액에서 제외합니다. 할인 후 순액 amount에만 기존 10%의 분자를 적용합니다. 기존 함수 시그니처는 유지합니다."),
]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path,data):
    path.write_bytes(json_bytes(data))


def ci(value):
    return {"value":value} if -(2**31)<=value<2**31 else {"failure":"overflow"}


def function_cases(stage):
    if stage==1:
        rows=[([n],ci(18 if n==2 else 5 if n==1 else 0)) for n in (-(2**31),0,1,2,3,2**31-1)]
    elif stage==2:
        rows=[([n],ci(3000 if n<120000 else 0)) for n in (-(2**31),99999,100000,119999,120000,120001,2**31-1)]
    elif stage==3:
        rows=[([n,c],ci((5000 if n>=100000 else 3000 if n>=50000 else 0) if c else 0))
              for n in (-(2**31),49999,50000,99999,100000,100001,2**31-1) for c in (False,True)]
    else:
        rows=[([n,d],ci(n*10)) for n,d in ((0,3000),(1000,7),(-1,3000),(214748364,3000),
                    (214748365,0),(-(2**31),2**31-1),(2**31-1,1),(42,-323))]
    return [dict(caseId=f"case_{i}",function=TASKS[stage-1][1],arguments=args,expected=expected)
            for i,(args,expected) in enumerate(rows,1)]


def quotation(input_, stage):
    # Independent oracle: currency rounding uses Decimal, not the host's integer formula or AIR.
    prefix=input_["policy"]
    effective=stage if prefix==3 else 0
    lines=[item["unitPrice"]*item["quantity"] for item in input_["items"]]
    subtotal=sum(lines)
    rates={0:0,1:5,2:10 if prefix==1 else 18 if effective>=1 else 15}
    rate=rates[input_["tier"]]
    rounded=lambda value: int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    discount=rounded(Decimal(subtotal)*Decimal(rate)/100)
    pre_coupon=subtotal-discount
    coupon=0
    if input_["coupon"] and pre_coupon>=50000:
        coupon=5000 if effective>=3 and pre_coupon>=100000 else 3000
    net=pre_coupon-coupon
    delivery=3000 if net < (120000 if effective>=2 else 100000) else 0
    vat=rounded(Decimal(net if effective>=4 else net+delivery)/10)
    return dict(lines=lines,subtotal=subtotal,rate=rate,discount=discount,couponDiscount=coupon,
                net=net,shipping=delivery,vat=vat,total=net+delivery+vat,policy=prefix)


def host_cases(sample,stage):
    rows=[]
    def add(label,input_):
        rows.append(dict(id=label,input=input_,expected=quotation(input_,stage)))
    for tier,coupon in [(0,False),(0,True),(1,True),(2,False),(2,True)]:
        for amount in (49999,50000,99999,100000,119999,120000,124999,125000):
            add(f"tier_{tier}_coupon_{int(coupon)}_{amount}",{**sample,"policy":3,"tier":tier,"coupon":coupon,
                "items":[dict(description="검증 품목",quantity=1,unitPrice=amount)]})
    for policy in (1,2,3):
        add(f"sample_v{policy}",{**sample,"policy":policy})
    return rows


def constant(id,value):
    return dict(id=id,op="const",type="i32",value=value)


def argument(id,name):
    return dict(id=id,op="arg",parameter=name)


def reference_operation(stage,doc):
    op,fn,_=TASKS[stage-1]
    body=next(f["body"] for f in doc["functions"] if f["id"]==fn)
    common=dict(op=op,function=fn)
    if stage==1:
        return dict(common,node=body["then"]["id"],value=18)
    if stage==2:
        return dict(common,node=body["id"],condition=dict(id=body["condition"]["id"],op="lt",
            left=argument("maintenance_ship_amount","amount"),right=constant("maintenance_ship_cut",120000)))
    if stage==3:
        return dict(common,node=body["then"]["id"],id="maintenance_coupon_branch",condition=dict(
            id="maintenance_coupon_eligible",op="le",left=constant("maintenance_coupon_cut",100000),
            right=argument("maintenance_coupon_amount","amount")),then=constant("maintenance_coupon_award",5000))
    return dict(common,body=dict(id="maintenance_vat",op="mul",left=argument("maintenance_vat_amount","amount"),
                                 right=constant("maintenance_vat_rate",10)))


def freeze(out):
    out.mkdir(parents=True)
    if BASE.read_bytes()!=(ORIGINAL/"pricing/v2/policy.air.json").read_bytes():
        raise RuntimeError("The original QuoteDesk policy source no longer matches.")
    if CONTRACT.read_bytes()!=(ORIGINAL/"pricing/v2/policy.contract.json").read_bytes():
        raise RuntimeError("The original QuoteDesk contract no longer matches.")
    sample=read(SAMPLE_PATH)["sample"]
    for stage in range(1,5):
        folder=out/f"stage-{stage}"
        folder.mkdir()
        save(folder/"function-cases.json",function_cases(stage))
        save(folder/"host-cases.json",host_cases(sample,stage))
    save(out/"oracle-lock.json",{
        p.relative_to(out).as_posix():digest(p.read_bytes()) for p in out.glob("stage-*/*-cases.json")})
    save(out/"baseline-hashes.json",dict(source=digest(BASE.read_bytes()),contract=digest(CONTRACT.read_bytes())))
    save(out/"sample.json",sample)


def sequence(out):
    before=BASE.read_bytes()
    contract=CONTRACT.read_bytes()
    locks=read(out/"oracle-lock.json")
    for stage in range(1,5):
        folder=out/f"stage-{stage}"
        source,permission,proposal,cases,archive=(folder/name for name in
            ("before.air.json","authorization.json","proposal.json","function-cases.json","published.zip"))
        assert digest(cases.read_bytes())==locks[cases.relative_to(out).as_posix()]
        source.write_bytes(before)
        request=reference_operation(stage,json.loads(before))
        from air_edit import scope
        selected={k:request[k] for k in scope(request)}
        save(permission,authorize(before,contract,[selected]))
        save(proposal,{"operations":[request]})
        result=run([str(v) for v in [sys.executable,"-B",ROOT/"scripts/air_edit.py",source,
            "--contract",CONTRACT,"--contract-sha256",digest(contract),"--approval",permission,
            "--approval-sha256",digest(permission.read_bytes()),"--proposal",proposal,"--cases",cases,
            "--cases-sha256",digest(cases.read_bytes()),"--output",archive]],cwd=ROOT,
            encoding="utf8",capture_output=True,timeout=220)
        save(folder/"apply-cli.json",dict(exit=result.returncode,stdout=result.stdout,stderr=result.stderr))
        if result.returncode:
            raise RuntimeError(result.stdout)
        with zipfile.ZipFile(archive) as bundle:
            for file in ("candidate.air.json","candidate.contract.json","receipt.json","validation.json"):
                (folder/file).write_bytes(bundle.read(file))
            before=bundle.read("candidate.air.json")
        print("Stage",stage,TASKS[stage-1][0],read(folder/"receipt.json")["acceptance"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=["freeze","sequence"])
    p.add_argument("output",type=Path)
    a=p.parse_args()
    b=a.output.resolve()
    if b==ROOT/"artifacts" or not b.is_relative_to(ROOT/"artifacts"):
        p.error("Use the repository artifacts directory.")
    (freeze if a.phase=="freeze" else sequence)(b)
