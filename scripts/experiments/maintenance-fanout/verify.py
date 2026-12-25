"""Exercise discovery and acceptance denials separately from the sampled trials."""
import argparse
from pathlib import Path

from baseline import checked_module, verify_locks
from experiment import rg_path
from fixture import policy_fn, read, write
from runtime import compile_module
from study import score
from workspace import lookup, query_index, validate_response

ROUND_CS = "cash && !issued ? checked(tens * 10 + (digit < 3 ? 0 : digit < 8 ? 5 : 10)) : checked(tens * 10 + digit)"
ROUND_AIR = ("(if issued (add (mul tens 10) digit) (if cash "
             "(if (lt digit 3) (mul tens 10) (if (lt digit 8) (add (mul tens 10) 5) (add (mul tens 10) 10)))"
             " (add (mul tens 10) digit)))")


def verify(base,output):
    lock=verify_locks(base)
    record=read(base/"hidden-targets.json")
    checks={}

    def reject(case,call,expected):
        try:
            call()
        except ValueError as error:
            assert expected in str(error),case
            checks[case]=dict(rejected=True,error=str(error))
        else:
            raise AssertionError(case)

    def fetch(mode,label):
        return lookup(base,mode,dict(find=label,detail="list"),label,lock["index"],rg_path())

    for label,count in (("Alpine",1),("Rhone",10),("Helvetia",100)):
        cs,air,index=(fetch(mode,label) for mode in ("cs","air","index"))
        assert cs[1]==air[1]==index[1] and air[0]==index[0]
        assert len(cs[1])==count==cs[0]["indirectCount"]
        checks[f"sameScope{count}"]=dict(direct=count,indirect=count,same=True,first=cs[1][0])
    reject("wrongIndex",lambda:query_index(base,"Alpine","0"*64),"Unapproved")
    reject("unapprovedLabel",lambda:lookup(base,"index",dict(find="Seaside",detail="summary"),
                                          "Alpine",lock["index"],None),"exact policy label")
    reject("unknownPolicy",lambda:query_index(base,"Missing",lock["index"]),"Unknown")
    common=dict(implementation="0",forward=["cash","issued"],select="callers")
    reject("arbitraryCSharp",lambda:validate_response(dict(common,implementation="System.Console.Read()"),"cs"),
           "Unsupported C#")
    reject("badForward",lambda:validate_response(dict(common,forward=["tens","issued"]),"air"),
           "approved boolean")
    first,ids,_=fetch("index","Rhone")
    receipt={}
    def check_scope(choice):
        score(base,dict(mode="index",scale=10,label="Rhone"),record,base/"qa",first["policy"],ROUND_AIR,
              ["cash","issued"],choice,ids,None,receipt)
    reject("omitted",lambda:check_scope(ids[1:]),"independently frozen scope")
    assert len(receipt["missing"])==1 and not receipt["overEdited"]
    checks["omitted"].update(missing=receipt["missing"],extra=receipt["overEdited"])
    stray=fetch("index","Alpine")[1][0]
    reject("overEdit",lambda:check_scope(ids+[stray]),"independently frozen scope")
    assert receipt["overEdited"]==[stray] and not receipt["missing"]
    checks["overEdit"].update(missing=receipt["missing"],extra=receipt["overEdited"])

    for mode,expr in (("cs",ROUND_CS),("air",ROUND_AIR),("index",ROUND_AIR)):
        for label in ("Alpine","Rhone","Helvetia"):
            context,profiles,_=fetch(mode,label)
            candidate=checked_module(base,mode,profiles[0],context["policy"],base/"qa"/label/mode,expr,["cash","issued"])
            assert candidate["ok"],(mode,label)
            checks[f"{label}/{mode}"]=dict(checked=candidate["isolation"]["matched"],sha256=candidate["dllSha256"])
    wrong=checked_module(base,"index",ids[0],first["policy"],base/"qa"/"swapped",ROUND_AIR,["issued","cash"])
    assert wrong["build"]["exit"]==0 and not wrong["ok"] and wrong["isolation"]["differences"]
    checks["incorrectPropagation"]=dict(rejected=True,matches=wrong["isolation"]["matched"],
                                       mismatches=len(wrong["isolation"]["differences"]))
    for lang in ("cs","air"):
        id_=ids[0]
        work=base/"qa"/("no-forward-"+lang)
        work.mkdir(parents=True,exist_ok=True)
        prior=base/"baseline"/lang/id_
        if lang=="cs":
            source=work/"candidate.cs"
            original=(prior/"candidate.cs").read_text(encoding="utf8")
            name=first["policy"].title()
            source.write_text(original.replace(f"{name}(int tens, int digit)",
                        f"{name}(int tens, int digit, bool cash, bool issued)"),encoding="utf8",newline="\n")
        else:
            source=work/"candidate.air.json"
            original=read(prior/"candidate.air.json")
            original["functions"][-1]=policy_fn(first["policy"],after=True)
            write(source,original)
        result=compile_module(lang,source,base/"contracts"/"after"/f"{id_}.json",work/"candidate.dll")
        assert result["exit"]!=0,(lang,result)
        checks[f"unchangedCallerRejected/{lang}"]=result
    verify_locks(base)
    write(output,checks)
    print(f"{len(checks)} checks passed",flush=True)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("base",type=Path)
    args.add_argument("output",type=Path)
    data=args.parse_args()
    verify(data.base.resolve(),data.output)
