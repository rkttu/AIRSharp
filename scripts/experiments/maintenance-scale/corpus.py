"""Generate executable QuoteDesk contract variations and an independent monetary oracle."""
from argparse import ArgumentParser
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"scripts"))
from air_context import create_index
from air_policy import digest, json_bytes

FEATURE=ROOT/"specs/012-maintenance-scale"
BASE=ROOT/"specs/011-structured-air-maintenance/fixtures"
TARGET="metro_partner"
SCALES=(1,10,100)
MODES=("cs","air","index")
CHANGED=("rate","shipping","coupon","vat_numerator")
REQUEST=("QuoteDesk의 metro_partner 계약만 변경합니다. VIP 2등급 할인율을 15에서 18로 올립니다. "
         "쿠폰 사용 때 등급 할인 후 금액이 100,000원 이상이면 5,000원을 공제합니다. 그 미만은 기존 쿠폰을 유지합니다. "
         "쿠폰 적용 후 120,000원 미만일 때 배송비가 발생합니다. 배송비 액수는 유지합니다. "
         "부가세는 배송비를 제외하고 순액에만 기존 세율을 적용합니다. 다른 공개 계약과 현행 정책은 유지합니다.")
REGIONS=("metro","harbor","north","island","delta","ridge","plains","valley","lake","coast")
CHANNELS=("partner","store","service","market","web","club","school","hospital","office","dealer")
LIMIT=2**31-1


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(json_bytes(value))


def sha(path):
    return digest(path.read_bytes())


def profile(index):
    region,channel=divmod(index,10)
    if not index:
        return dict(id=TARGET,vip=15,standard=5,floor=50000,credit=3000,delivery=3000,free=100000,vat=10)
    return dict(id=f"{REGIONS[region]}_{CHANNELS[channel]}",vip=10+(index%9),standard=3+(index//5%6),
                floor=35000+region*2100+channel*650,credit=1000+(index%7)*350,
                delivery=1800+region*180+channel*50,free=85000+region*3300+channel*1700,vat=8+(index%4))


def bodies(table,base):
    next_id=0
    def node(op,**fields):
        nonlocal next_id
        next_id+=1
        return dict(id=f"x{next_id}",op=op,**fields)
    def num(value):
        return node("const",type="i32",value=value)
    def arg(name):
        return node("arg",parameter=name)
    def call(name,*args):
        return node("call",function=name,args=list(args))
    def binary(op,a,b):
        return node(op,left=a,right=b)
    def branch(condition,yes,no):
        return node("if",condition=condition,then=yes,**{"else":no})
    functions=deepcopy(base["functions"])
    by_name={f["id"]:f for f in functions}
    by_name["rate"]["body"]=branch(binary("eq",arg("tier"),num(2)),num(table["vip"]),call("standard_rate",arg("tier")))
    by_name["coupon"]["body"]=branch(arg("coupon"),branch(binary("lt",arg("amount"),call("coupon_floor")),
                                       num(0),call("coupon_credit")),num(0))
    by_name["shipping"]["body"]=branch(binary("lt",arg("amount"),call("free_limit")),call("delivery_fee"),num(0))
    by_name["vat_numerator"]["body"]=binary("mul",binary("add",arg("amount"),arg("delivery")),call("vat_rate"))
    helpers=[
        ("standard_rate","StandardRate",[dict(id="tier",type="i32")],branch(binary("eq",arg("tier"),num(1)),num(table["standard"]),num(0))),
        ("coupon_floor","CouponFloor",[],num(table["floor"])),
        ("coupon_credit","CouponCredit",[],num(table["credit"])),
        ("delivery_fee","DeliveryFee",[],num(table["delivery"])),
        ("free_limit","FreeLimit",[],num(table["free"])),
        ("vat_rate","VatRate",[],num(table["vat"]))
    ]
    for id_, name, parameters, body in helpers:
        functions.append(dict(id=id_,name=name,parameters=parameters,returns="i32",effects=[],failures=[],body=body))
    return dict(schemaVersion="0.1",moduleId=table["id"],functions=functions)


def signature(doc):
    return dict(schemaVersion="0.1",moduleId=doc["moduleId"],functions=[
        dict({k:v for k,v in fn.items() if k not in ("failures","body")},allowedFailures=fn["failures"])
        for fn in doc["functions"]])


def render(node, functions=None):
    op=node["op"]
    if op=="const":
        return json.dumps(node["value"])
    if op=="arg":
        return node["parameter"]
    if op=="call":
        values=[render(a,functions) for a in node["args"]]
        if functions is None:
            return "("+" ".join([node["function"],*values])+")"
        return functions[node["function"]]+"("+", ".join(values)+")"
    fields=("condition","then","else") if op=="if" else ("left","right")
    values=[render(node[key],functions) for key in fields]
    if functions is None:
        return "("+" ".join([op,*values])+")"
    if op=="if":
        return f"({values[0]} ? {values[1]} : {values[2]})"
    operator={"add":"+","sub":"-","mul":"*","eq":"==","lt":"<","le":"<="}[op]
    text=f"({values[0]} {operator} {values[1]})"
    return "checked"+text if op in ("add","sub","mul") else text


def csharp(doc):
    names={f["id"]:f["name"] for f in doc["functions"]}
    lines=[f"// Pricing profile {doc['moduleId']}", "namespace AIRSharp.Generated;", "public static class AirExports", "{"]
    for fn in doc["functions"]:
        params=", ".join(("int" if p["type"]=="i32" else "bool")+" "+p["id"] for p in fn["parameters"])
        lines.append(f"    public static int {fn['name']}({params}) => {render(fn['body'],names)};")
    lines.append("}")
    return "\n".join(lines)+"\n"


def cents(value):
    return int(value.quantize(Decimal("1"),rounding=ROUND_HALF_UP))


def quote(table,values,after):
    # Independent program in monetary units, without expression nodes or either evaluator.
    price,quantity,tier,enabled=values
    gross=price*quantity
    rate=table["standard"] if tier==1 else (18 if after else table["vip"]) if tier==2 else 0
    rebate=cents(Decimal(gross)*Decimal(rate)/100)
    eligible=gross-rebate
    bonus=(5000 if after and eligible>=100000 else table["credit"] if eligible>=table["floor"] else 0) if enabled else 0
    net=eligible-bonus
    freight=table["delivery"] if net<(120000 if after else table["free"]) else 0
    tax=cents(Decimal(net if after else net+freight)*Decimal(table["vat"])/100)
    return dict(line=gross,subtotal=gross,rate=rate,discount=rebate,coupon=bonus,shipping=freight,vat=tax,total=net+freight+tax)


def oracle(table,after=False):
    high=120000 if after else table["free"]
    rows=[]
    def add(method,args,value):
        rows.append(dict(method=method,args=args,expected=value))
    for amount in sorted({0,49999,50000,99999,100000,119999,120000,150000,152003,table["floor"]-1,
                    table["floor"],table["free"]-1,table["free"]}):
        for tier,coupon in ((0,True),(1,True),(2,False),(2,True)):
            sample=[amount,1,tier,coupon]
            add("$quote",sample,quote(table,sample,after))
    for amount in (high-1,high,high+1):
        add("Shipping",[amount],{"value":table["delivery"] if amount<high else 0})
    for amount in (table["floor"]-1,table["floor"],99999,100000):
        for flag in (False,True):
            award=(5000 if after and amount>=100000 else table["credit"] if amount>=table["floor"] else 0) if flag else 0
            add("Coupon",[amount,flag],{"value":award})
    for name,key in (("CouponFloor","floor"),("CouponCredit","credit"),("DeliveryFee","delivery"),
                     ("FreeLimit","free"),("VatRate","vat")):
        add(name,[],{"value":table[key]})
    add("StandardRate",[1],{"value":table["standard"]})
    add("Line",[LIMIT,2],{"failure":"overflow"})
    for amount,delivery in ((LIMIT,1),(42,table["delivery"]),(0,table["delivery"]),(12,LIMIT)):
        total=(amount if after else amount+delivery)*table["vat"]
        add("VatNumerator",[amount,delivery],{"value":total} if total<=LIMIT else {"failure":"overflow"})
    return rows


def roster():
    return [dict(id=f"n{scale}-r{repeat+1}-{mode}",scale=scale,repeat=repeat+1,position=slot+1,mode=mode)
        for repeat in range(3) for scale in SCALES[repeat:]+SCALES[:repeat]
        for slot,mode in enumerate(MODES[(SCALES.index(scale)+repeat)%3:]+MODES[:(SCALES.index(scale)+repeat)%3])]


def freeze(out):
    out.mkdir(parents=True)
    code=read(BASE/"baseline.air.json")
    shared={}
    for scale in SCALES:
        zone=out/f"scale-{scale}"
        measured=dict(profiles=scale,functions=0,edges=0,airBytes=0,csBytes=0,contractBytes=0,airNodes=0)
        for count in range(scale):
            config=profile(count)
            identifier=config["id"]
            module=bodies(config,code)
            module_ref=signature(module)
            stem=f"rules_{digest(identifier.encode())[:10]}"
            source=zone/"air"/(stem+".air.json")
            contract=zone/"air"/(stem+".contract.json")
            cs=zone/"cs"/(stem+".cs")
            write(source,module)
            write(contract,module_ref)
            cs.parent.mkdir(exist_ok=True)
            cs.write_text(csharp(module),encoding="utf8",newline="\n")
            selected=zone/"oracle"/(identifier+".json")
            write(selected,oracle(config))
            measured["functions"]+=len(module["functions"])
            measured["airBytes"]+=source.stat().st_size
            measured["csBytes"]+=cs.stat().st_size
            measured["contractBytes"]+=contract.stat().st_size
        write(zone/"changed-oracle.json",oracle(profile(0),True))
        start=time.perf_counter()
        index=create_index(zone/"air")
        write(zone/"index.json",index)
        measured["indexSeconds"]=time.perf_counter()-start
        measured["edges"]=sum(len(deps) for p in index["profiles"].values() for deps in p["edges"].values())
        def count_nodes(val):
            return (int("op" in val)+sum(count_nodes(v) for v in val.values()) if isinstance(val,dict)
                    else sum(count_nodes(v) for v in val) if isinstance(val,list) else 0)
        measured["airNodes"]=sum(count_nodes(read(path)) for path in (zone/"air").glob("*.air.json"))
        measured["indexBytes"]=(zone/"index.json").stat().st_size
        shared[scale]=measured
    write(out/"sizes.json",shared)
    fixed=[p for p in out.rglob("*") if p.is_file()]
    fixed.extend([Path(__file__).resolve(),ROOT/"scripts/air_context.py",ROOT/"scripts/air_edit.py",FEATURE/"spec.md"])
    write(out/"inputs.json",dict(locks={str(f.relative_to(ROOT).as_posix()):sha(f) for f in fixed},
                                schedule=roster(),request=REQUEST))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    out=p.parse_args().output.resolve()
    if not out.is_relative_to(ROOT/"artifacts") or out==ROOT/"artifacts":
        p.error("Use a new path under artifacts.")
    freeze(out)
