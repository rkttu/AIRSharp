"""Freeze a fixed QuoteDesk module graph, stored quotes and a hidden money oracle."""
import argparse
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent/"maintenance-scale"))
from corpus import MODES, read, render, sha, signature, write
from air_policy import digest, lower_expression

POLICIES = (("sable","Alpine",1), ("cedar","Rhone",10), ("pearl","Helvetia",100), ("dune","Seaside",9))
VARIABLES = ("tens","digit","cash","issued")
SIZES = (1,10,100)
LIMIT = 2**31-1
SEED = 59371
INT_ARGS = VARIABLES[:2]
OLD_RULE = "(add (mul tens 10) digit)"


def args(names):
    return [dict(id=name,type="i32" if name in INT_ARGS else "bool") for name in names]


def function(id_, name, names, expression, calls):
    return dict(id=id_,name=name,parameters=args(names),returns="i32",effects=[],failures=["overflow"],
                body=lower_expression(expression, {}, set(names), calls))


def policy_fn(key, expression=OLD_RULE, after=False):
    return function(key,key.title(),VARIABLES if after else INT_ARGS,expression,{})


def consumer_fn(key, surcharge):
    return function("quote_final","QuoteFinal",VARIABLES,f"({key} (add tens {surcharge}) digit)",{key:2})


def report_fn():
    return function("statement_total","StatementTotal",VARIABLES,"(quote_final tens digit cash issued)",{"quote_final":4})


def roster():
    return [dict(id=f"s{size}-r{repeat+1}-{mode}",scale=size,repeat=repeat+1,position=slot+1,
                 mode=mode,label=next(label for _,label,count in POLICIES if count==size))
            for repeat in range(3) for size in SIZES[repeat:]+SIZES[:repeat]
            for slot,mode in enumerate(MODES[(SIZES.index(size)+repeat)%3:]+MODES[:(SIZES.index(size)+repeat)%3])]


def corpus_roster():
    ids = [f"q_{digest(str(i).encode())[:7]}" for i in range(120)]
    rng = random.Random(SEED)
    rng.shuffle(ids)
    start = 0
    for key,label,count in POLICIES:
        for n,profile in enumerate(ids[start:start+count],start):
            yield dict(id=profile,policy=key,label=label,surcharge=(n*11+5)%13)
        start += count


def expected(values, surcharge, after):
    tens,digit,cash,issued = values
    exact = (tens+surcharge)*10+digit
    if after and cash and not issued:
        money = int((Decimal(exact)/5).quantize(Decimal(1),rounding=ROUND_HALF_UP))*5
    else:
        money = exact
    return {"value":money} if money<=LIMIT else {"failure":"overflow"}


def oracle(profile, archive, after):
    fee = profile["surcharge"]
    cases = []
    standard = [(9,digit,cash,issued) for digit in range(10) for cash in (False,True) for issued in (False,True)]
    extremes = [(LIMIT//10-fee,digit,cash,issued) for digit in (7,8) for cash in (False,True) for issued in (False,True)]
    for method,vectors in (("QuoteFinal",standard+extremes),("StatementTotal",standard[::2]+extremes)):
        for values in vectors:
            cases.append(dict(method=method,args=list(values),expected=expected(values,fee,after)))
    for item in archive:
        cases.append(dict(method="StatementTotal",args=item["args"],expected={"value":item["storedTotal"]},
                          issuedId=item["id"]))
    return cases


def module(base, mode, kind, name):
    return base/"source"/mode/kind/(name+(".cs" if mode=="cs" else ".json"))


def csharp_line(fn, others):
    # Reuse fixture rendering so both source languages implement the same fixed policy graph.
    names={f["id"]:f["name"] for f in others}
    parameters=", ".join(("int" if p["type"]=="i32" else "bool")+" "+p["id"] for p in fn["parameters"])
    return f"    public static int {fn['name']}({parameters}) => {render(fn['body'],names)};"


def freeze(base):
    base.mkdir(parents=True)
    roots = [dict(id=key,label=label) for key,label,_ in POLICIES]
    profiles = list(corpus_roster())
    for key,label,_ in POLICIES:
        fn = policy_fn(key)
        write(module(base,"air","policies",key),dict(label=label,function=fn))
        cs = module(base,"cs","policies",key)
        cs.parent.mkdir(parents=True,exist_ok=True)
        cs.write_text(f"// Desk policy label {label}\n{csharp_line(fn, [])}\n",encoding="utf8",newline="\n")

    for profile in profiles:
        id_,key,fee = (profile[k] for k in ("id","policy","surcharge"))
        fn,report = consumer_fn(key,fee),report_fn()
        docs = [
            ("consumers",dict(function=fn),csharp_line(fn,[policy_fn(key)])),
            ("reports",dict(consumer=id_,function=report),f"// Consumer {id_}\n{csharp_line(report,[fn])}"),
        ]
        for kind,value,text in docs:
            write(module(base,"air",kind,id_),value)
            cs = module(base,"cs",kind,id_)
            cs.parent.mkdir(parents=True,exist_ok=True)
            cs.write_text(text+"\n",encoding="utf8",newline="\n")
        archived = [dict(id=f"issued-{id_}-{digit}",args=[40,digit,cash,True],
                         storedTotal=expected([40,digit,cash,True],fee,False)["value"],version=1)
                    for digit,cash in ((2,True),(7,True),(8,False))]
        write(base/"issued"/f"{id_}.json",archived)
        write(base/"oracle"/"before"/f"{id_}.json",oracle(profile,archived,False))
        write(base/"oracle"/"after"/f"{id_}.json",oracle(profile,archived,True))
        before=dict(schemaVersion="0.1",moduleId=id_,functions=[fn,report,policy_fn(key)])
        after=dict(schemaVersion="0.1",moduleId=id_,functions=[fn,report,policy_fn(key,after=True)])
        write(base/"contracts"/"before"/f"{id_}.json",signature(before))
        write(base/"contracts"/"after"/f"{id_}.json",signature(after))
    write(base/"hidden-targets.json",dict(profiles=profiles,roots=roots))
    write(base/"schedule.json",roster())


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base",type=Path)
    run=cli.parse_args()
    base=run.base.resolve()
    if not base.is_relative_to(ROOT/"artifacts") or base==ROOT/"artifacts":
        cli.error("Use a fresh path under artifacts.")
    freeze(base)
