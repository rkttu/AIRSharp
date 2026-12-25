"""Run a separate first-block replay with previously unseen value edits."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import importlib.util
import shutil
import time

spec=importlib.util.spec_from_file_location("policy_cohort",Path(__file__).with_name("run.py"))
core=importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

CHANGES={
    "order": ("쿠폰 공제액을 3000원에서 3600원으로, 배송비를 2500원에서 2800원으로 바꿉니다. 경계와 다른 규칙은 유지합니다.",3600,2800),
    "service": ("쿠폰 공제액을 1800원에서 2100원으로, 방문비를 1100원에서 1400원으로 바꿉니다. 경계와 다른 규칙은 유지합니다.",2100,1400),
}


def expectation(task, args, changed):
    amount,member,has_coupon=args
    if amount<=0:
        return {"value":0}
    if amount>2_000_000_000:
        return {"failure":"overflow"}
    credit=0 if not member else 12000 if amount>=100000 else 6000 if amount>=60000 else 0
    value=amount-credit
    order=task=="order"
    eligible=value >= (70000 if order else 40000)
    if has_coupon and eligible:
        value-=CHANGES[task][1] if changed else (3000 if order else 1800)
    has_fee=value<55000 if order else value<=30000
    if has_fee:
        value+=CHANGES[task][2] if changed else (2500 if order else 1100)
    return {"value":value}


def freeze(base):
    base.mkdir(parents=True)
    core.case_inputs(base)
    for task in CHANGES:
        original=core.read(base/f"{task}-new-oracle.json")
        args={tuple(case["arguments"]) for case in original}
        for amount in ([55001,57200,69399,70001,75999,76001] if task=="order" else
                        [30002,31200,37899,40001,42099,44000]):
            args.update((amount,member,coupon) for member in (False,True) for coupon in (False,True))
        rows=[]
        for i,item in enumerate(sorted(args),1):
            expected=expectation(task,item,True)
            rows.append(dict(caseId=f"holdout_{i}",function="evaluate",arguments=item,expected=expected,
                             unchanged=expected==expectation(task,item,False)))
        core.write(base/f"{task}-edit-oracle.json",rows)
    paths=[p for p in base.rglob("*") if p.is_file()]
    paths += [Path(__file__).resolve(), core.HERE/"run.py", core.TOOL, core.AIR, core.ISOLATION,
              core.FEATURE/"holdout.md"]
    core.write(base/"protocol.json",dict(locks={p.relative_to(core.ROOT).as_posix():core.sha(p) for p in paths},
               entries={task:change[0] for task,change in CHANGES.items()}))


def run(base, primary):
    core.verify_lock(core.read(base/"protocol.json"))
    if (base/"trials").exists():
        raise ValueError("Use a fresh folder for the holdout.")
    prior=core.read(primary/"results.json")
    if prior["accountStop"]:
        raise RuntimeError("The primary run applied the predefined account stop.")
    core.CHANGE_NAMES=("coupon_credit","charge")
    for task, (text,_,_) in CHANGES.items():
        core.RULES[task]=(core.RULES[task][0],text)
    original_text=core.compact_edit
    def prompt(task, values):
        return original_text(task,values).replace("charge_limit은 배송 또는 방문비 경계입니다.",
                                                 "charge는 배송비 또는 방문비입니다.")
    core.compact_edit=prompt
    selected=[row for row in prior["rows"] if row["block"] in (1,2)]
    start=time.perf_counter()
    summaries=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for task in ("order","service"):
            block=[row for row in selected if row["task"]==task]
            def apply(row):
                previous=row["new"].get("acceptedFile")
                return core.run_phase(base,row,"edit",previous) if previous else {
                    "stage":"edit","passed":False,"attempts":[],"skipped":"initial not accepted"}
            for row, outcome in zip(block,pool.map(apply,block),strict=True):
                summaries.append(dict(id=row["id"],task=task,arm=row["arm"],edit=outcome))
    core.verify_lock(core.read(base/"protocol.json"))
    core.write(base/"results.json",dict(model=core.protocol.MODEL,rows=summaries,wallSeconds=time.perf_counter()-start,
                                       accountStop=core.enrollment.BLOCKED.is_set()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["freeze","run"])
    parser.add_argument("folder",type=Path)
    parser.add_argument("--primary",type=Path)
    args=parser.parse_args()
    folder=args.folder.resolve()
    if folder==core.ROOT/"artifacts" or not folder.is_relative_to(core.ROOT/"artifacts"):
        parser.error("Use a fresh folder under artifacts.")
    if args.action=="freeze":
        freeze(folder)
    else:
        if not args.primary:
            parser.error("run requires --primary.")
        run(folder,args.primary.resolve())
