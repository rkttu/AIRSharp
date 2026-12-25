"""Build the two approved quote policy DLLs and package either independent UI."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"library-economics"))
from protocol import Ast,document,write,read,sha
from harness import air,record,must

FEATURE=ROOT/"specs/009-quote-app-study"
PROJECT=ROOT/"samples/quote-app-study/Host/QuoteDesk.csproj"


def functions(vip):
    a=Ast()
    def op(name,left,right):
        return a.binary(name,a.arg(left),a.arg(right))
    def cond(op,name,value):
        return a.binary(op,a.arg(name),a.const(value))
    def fn(id,name,params,body,overflow=False):
        return dict(id=id,name=name,parameters=[dict(id=p,type="bool" if p=="coupon" else "i32") for p in params],
                    returns="i32",effects=[],failures=["overflow"] if overflow else [],body=body)
    return [
        fn("line","Line",("unit_price","quantity"),op("mul","unit_price","quantity"),True),
        fn("accumulate","Accumulate",("total","amount"),op("add","total","amount"),True),
        fn("rate","Rate",("tier",),a.branch(cond("eq","tier",2),a.const(vip),
            a.branch(cond("eq","tier",1),a.const(5),a.const(0)))),
        fn("discount_numerator","DiscountNumerator",("amount","rate"),op("mul","amount","rate"),True),
        fn("subtract","Subtract",("amount","discount"),op("sub","amount","discount"),True),
        fn("coupon","Coupon",("amount","coupon"),a.branch(a.arg("coupon"),
            a.branch(cond("lt","amount",50000),a.const(0),a.const(3000)),a.const(0))),
        fn("shipping","Shipping",("amount",),a.branch(cond("lt","amount",100000),a.const(3000),a.const(0))),
        fn("vat_numerator","VatNumerator",("amount","delivery"),a.binary("mul",op("add","amount","delivery"),a.const(10)),True),
        fn("total","Total",("amount","delivery","vat"),a.binary("add",op("add","amount","delivery"),a.arg("vat")),True)
    ]


def compile_base(base):
    base.mkdir(parents=True,exist_ok=True)
    for version,rate in ((1,10),(2,15)):
        path=base/"pricing"/f"v{version}"
        path.mkdir(parents=True)
        source,contract=path/"policy.air.json",path/"policy.contract.json"
        fns=functions(rate)
        for dest,is_contract in ((source,False),(contract,True)):
            doc=document(fns,contract=is_contract)
            doc["moduleId"]="quote_pricing"
            write(dest,doc)
        compiled=path/"compiled"
        must(record(path/"cli.json",air("build",source,contract,"--backend","cil","--out",compiled)))
        must(record(path/"ilspy.json",["ilspycmd","--disable-updatecheck","-il",compiled/"module.dll"]))
        (path/"module.sha256").write_text(sha(compiled/"module.dll")+"\n",encoding="utf8",newline="\n")
    must(record(base/"host-build.json",["dotnet","publish",PROJECT,"-c","Release","-o",base/"host"],timeout=180))


def package(base, mode, phase, candidate, folder=None):
    target=folder or base/"apps"/mode/phase
    host=base/"host-final" if (base/"host-final/QuoteDesk.dll").is_file() else base/"host"
    shutil.copytree(host,target)
    (target/"variant.txt").write_text(mode+"\n",encoding="utf8",newline="\n")
    write(target/"sample.json",read(FEATURE/"oracle.json")["sample"])
    for policy in ("v1","v2"):
        source=base/"pricing"/policy
        destination=target/"pricing"/policy
        destination.mkdir(parents=True)
        shutil.copyfile(source/"compiled/module.dll",destination/"module.dll")
        shutil.copyfile(source/"module.sha256",destination/"module.sha256")
    (target/"wwwroot").mkdir(exist_ok=True)
    shutil.copyfile(candidate,target/"wwwroot/index.html")
    write(target/"package.json",dict(mode=mode,phase=phase,htmlSha256=sha(candidate),hostSha256=sha(target/"QuoteDesk.dll"),
         policySha256={p:sha(target/"pricing"/p/"module.dll") for p in ("v1","v2")}))
    return target


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("--mode",choices=["conversation","speckit"])
    parser.add_argument("--phase",choices=["new","edit"])
    parser.add_argument("--try-number",type=int,default=1)
    parser.add_argument("--suffix",default="")
    args=parser.parse_args()
    base=args.base.resolve()
    if args.mode:
        candidate=base/args.mode/args.phase/f"try-{args.try_number}/index.html"
        print(package(base,args.mode,args.phase,candidate,
                      base/"apps"/args.mode/(args.phase+args.suffix)))
    else:
        compile_base(base)
