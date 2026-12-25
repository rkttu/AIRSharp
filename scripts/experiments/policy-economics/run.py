"""Paired B, E and policy-edit evaluation on the frozen 008 tasks and tooling."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS / "experiments/library-economics"), str(SCRIPTS)]
import protocol
import run as enrollment
from harness import AIR, RUNNER, ISOLATION, air, isolated, score as original_score, statically_inspect, record
from air_policy import authorize, checked_read, digest, json_bytes, parse_policy, PolicyError

ARMS = ("B", "E", "E+")
NAMES = ("coupon_min", "coupon_credit", "charge_limit", "charge")
CHANGE_NAMES = ("coupon_min", "charge_limit")
FEATURE = ROOT / "specs/010-air-policy-edit"
ORIGINAL = ROOT / "artifacts/library-economics-008-annotated"
RULES = protocol.TASKS
read, sha, write = protocol.read, protocol.sha, protocol.write
TOOL = SCRIPTS / "air_policy.py"
ORDER = ("order", "service") * 3


def layout():
    return [dict(id=f"{i+1:02}-{arm.replace('+','p')}", arm=arm, task=task, position=slot+1, block=i+1)
            for i, task in enumerate(ORDER)
            for slot, arm in enumerate(ARMS[i % 3:] + ARMS[:i % 3])]


def compact_new(task):
    return """설명·도구 호출 없이 JSON 객체만 출력합니다.
형식은 {"version":1,"literals":{"coupon_min":정수,"coupon_credit":정수,"charge_limit":정수,"charge":정수},"body":"접두식"}입니다.
본문에서 네 정책값은 각각 $coupon_min, $coupon_credit, $charge_limit, $charge로 참조합니다.
입력 amount:i32, member:bool, coupon:bool, 반환 i32입니다. 정수와 true/false를 사용할 수 있습니다.
(add a b), (sub a b), (mul a b)는 checked, (lt a b), (le a b), (eq a b)는 비교, (if c t f)는 선택 분기만 평가합니다.
(credit amount member)는 승인된 순수 회원 적립금 i32입니다. 실제로 호출해 원금에서 먼저 차감합니다.
amount<=0은 즉시 0, amount>2000000000은 즉시 checked(amount+500000000)입니다.
나머지 금액 정책
""" + RULES[task][0] + "\n"


def compact_edit(task, permitted):
    names = ", ".join(permitted)
    return (
        "설명·도구 호출 없이 JSON 객체만 출력합니다. "
        f"형식은 {{\"set\":{{{', '.join(json.dumps(n)+':정수' for n in permitted)}}}}}입니다.\n"
        f"이전 정책값 {json.dumps(permitted, separators=(',', ':'))}\n"
        f"승인한 {names}만 수정합니다. charge_limit은 배송 또는 방문비 경계입니다.\n"
        + RULES[task][1] + "\n"
    )


def case_inputs(base):
    keep = ("feed", "assets", "template-A", "template-B", "NuGet.Config", "linked.contract.json",
            "direct.contract.json", "library.air.json", "prepare.json", "library-probe.json")
    for name in keep:
        path = ORIGINAL / name
        if path.is_dir():
            shutil.copytree(path, base / name)
        else:
            shutil.copy2(path, base / name)
    (base / "nuget-cache").mkdir()
    path = base / "NuGet.Config"
    config = path.read_text(encoding="utf-8")
    config = config.replace((ROOT / "artifacts/library-economics-008/feed").as_posix(), (base / "feed").as_posix())
    path.write_text(config, encoding="utf-8", newline="\n")
    for task in RULES:
        for phase in ("new", "edit"):
            name = f"{task}-{phase}-oracle.json"
            source = ORIGINAL / name
            committed = ROOT / "specs/008-library-economics/fixtures" / name
            if sha(source) != sha(committed):
                raise RuntimeError(f"Historical case source changed: {name}")
            shutil.copy2(source, base / name)


def freeze(base):
    base.mkdir(parents=True)
    start = time.perf_counter()
    case_inputs(base)
    cohort = layout()
    for trial in cohort:
        text = compact_new(trial["task"]) if trial["arm"] == "E+" else protocol.prompt(trial["arm"], trial["task"], "new")
        path = base / "prompts" / f"{trial['id']}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    requirements = list(FEATURE.glob("*.md")) + [TOOL, HERE / "run.py", AIR, RUNNER / "AIRSharp.SandboxRunner.dll", ISOLATION]
    requirements += list(AIR.parent.glob("*.dll"))
    requirements += list((SCRIPTS / "experiments/library-economics").glob("*.py"))
    for path in base.rglob("*"):
        if path.is_file():
            requirements.append(path)
    locks = {p.relative_to(ROOT).as_posix(): sha(p) for p in requirements}
    write(base / "protocol.json", dict(model=protocol.MODEL, flags=protocol.FLAGS, workers=3,
         codexVersion=subprocess.check_output(["codex","--version"],text=True).strip(),
         revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
         frozenAt=datetime.now(UTC).isoformat(), schedule=cohort, locks=locks,
         copyingAndLockSeconds=time.perf_counter()-start))


def verify_lock(manifest):
    for name, expected in manifest["locks"].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"Frozen experiment input changed: {name}")


def tool_command(base, verb, path, out, *args):
    library, contract = base / "library.air.json", base / "linked.contract.json"
    return [sys.executable,"-B",TOOL,verb,path,"--air",AIR,"--entry","evaluate",
            "--contract",contract,"--contract-sha256",sha(contract),
            "--library",library,"--library-sha256",sha(library),"--out",out,*args]


def brief(result):
    try:
        reply = json.loads(result["stdout"])
        rows = reply.get("diagnostics")
        r = rows[0] if rows else reply
        return " ".join(str(r.get(k,""))[:80] for k in ("code","path","message")).strip()[:200]
    except (ValueError, TypeError, KeyError):
        return "Policy tool failed."


def eval_policy(base, path, answer, trial, stage, previous):
    start = time.perf_counter()
    empty = dict(passed=False,cases=0,matches=0)
    src = path / "response.txt"
    if stage == "new":
        try:
            policy = parse_policy(answer.encode("utf8"))
            values = policy["literals"]
            if set(values) != set(NAMES) or any(type(v) is not int for v in values.values()):
                raise PolicyError("POL1002","Declare the four required i32 policy names.")
        except PolicyError as error:
            return dict(empty, failure=error.code, hint=str(error)[:140], seconds=time.perf_counter()-start)
    else:
        policy_path = path / "edited.policy.json"
        permission = path / "authorization.json"
        write(permission, authorize(previous.read_bytes(), CHANGE_NAMES))
        result = record(path / "apply.json", tool_command(base,"apply",previous,policy_path,
                     "--patch",src,"--authorization",permission,"--authorization-sha256",sha(permission)))
        if result["exit"]:
            return dict(empty, failure="policy edit", hint=brief(result), seconds=time.perf_counter()-start)
        src = policy_path
    lowered = path / "candidate.air.json"
    cmd = record(path / "emit.json", tool_command(base,"emit",src,lowered))
    if cmd["exit"]:
        return dict(empty,failure="policy emit",hint=brief(cmd),seconds=time.perf_counter()-start)
    transform = time.perf_counter()-start
    contract = base / "linked.contract.json"
    build = record(path / "build.json", air("build",lowered,contract,"--backend","cil","--out",path/"cil"))
    dll = path / "cil/module.dll"
    if build["exit"]:
        return dict(empty,failure="build or approval",hint=brief(build),seconds=time.perf_counter()-start,
                    transformationSeconds=transform)
    if not statically_inspect(base,path,dll,"E"):
        return dict(empty,failure="public ABI or mandatory library call",seconds=time.perf_counter()-start,
                    transformationSeconds=transform)
    data = read(base/f"{trial['task']}-{stage}-oracle.json")
    rows = []
    for case in data:
        actual, loaded, error = isolated(dll,case["arguments"])
        rows.append(dict(**case,observed=actual,passed=actual==case["expected"],loadedAssets=loaded,error=error))
    write(path/"observations.json",rows)
    passed = all(row["passed"] for row in rows)
    return dict(passed=passed,cases=len(rows),matches=sum(r["passed"] for r in rows),
        unchangedMatches=sum(r["passed"] and r["unchanged"] for r in rows),
        unchangedCases=sum(r["unchanged"] for r in rows),dllSha256=sha(dll),
        seconds=time.perf_counter()-start,transformationSeconds=transform,
        **({} if passed else {"failure":"runner" if any(r["error"] for r in rows) else "behavior"}))


def run_phase(base, trial, stage, previous):
    history = []
    prior_answer, last = "", None
    arm, task = trial["arm"], trial["task"]
    previous = ROOT / previous if previous else None
    enrich = arm == "E+"
    context_started = time.perf_counter()
    allowed = authorize(previous.read_bytes(), CHANGE_NAMES)["editable"] if previous and enrich else None
    old_text = previous.read_text(encoding="utf-8") if previous and not enrich else None
    context_seconds = time.perf_counter() - context_started
    for number in (1,2):
        if enrollment.BLOCKED.is_set():
            break
        path = base/"trials"/trial["id"]/stage/f"try-{number}"
        if stage=="new":
            text=(base/"prompts"/f"{trial['id']}.txt").read_text(encoding="utf-8")
        elif enrich:
            text=compact_edit(task,allowed)
        else:
            text=protocol.prompt(arm,task,stage,old_text)
        if last:
            if enrich:
                detail=last.get("hint",last.get("failure","candidate failed"))[:200]
                text+=f"실패 분류 {detail}\n직전 출력 일부 {prior_answer[:400]}\n"
            else:
                text=protocol.prompt(arm,task,stage,old_text,last["failure"]+"\n직전 답안\n"+prior_answer)
        answer, model=enrollment.infer(path,text)
        if model["exit"] or not model["threadId"] or not answer or model["unexpectedTools"] or model["messages"]!=1:
            last=dict(passed=False,failure="inference or output protocol",seconds=0)
        elif enrich:
            last=eval_policy(base,path,answer,trial,stage,previous)
        else:
            last=original_score(base,path,answer,trial,stage)
        write(path/"score.json",last)
        prior_answer=answer or ""
        history.append(dict(tryNumber=number,inference=model,verification=last,
            path=path.relative_to(ROOT).as_posix(),promptBytes=(path/"prompt.txt").stat().st_size,
            responseBytes=(path/"response.txt").stat().st_size if answer else 0,
            priorContextSeconds=context_seconds if number==1 else 0))
        print(f"{trial['id']} {stage} #{number} {last.get('failure','pass')} {last.get('matches','')}",flush=True)
        if last["passed"]:
            stable = "edited.policy.json" if enrich and stage=="edit" else "response.txt"
            return dict(stage=stage,passed=True,attempts=history,acceptedFile=(path/stable).relative_to(ROOT).as_posix())
    return dict(stage=stage,passed=False,attempts=history,
                skipped="account stop" if not history and enrollment.BLOCKED.is_set() else None)


def experiment(base):
    manifest=read(base/"protocol.json")
    verify_lock(manifest)
    if (base/"trials").exists():
        raise ValueError("New sessions require a fresh experiment folder.")
    wall=time.perf_counter()
    slots=manifest["schedule"]
    accum={trial["id"]:dict(trial) for trial in slots}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for stage in ("new","edit"):
            for index in range(0,len(slots),3):
                block=slots[index:index+3]
                def step(trial):
                    previous=accum[trial["id"]].get("new",{}).get("acceptedFile")
                    if stage=="edit" and not previous:
                        return dict(stage=stage,passed=False,attempts=[],skipped="initial not accepted")
                    return run_phase(base,trial,stage,previous)
                for trial,result in zip(block,pool.map(step,block),strict=True):
                    accum[trial["id"]][stage]=result
                write(base/"checkpoint.json",list(accum.values()))
    verify_lock(manifest)
    write(base/"results.json",dict(rows=list(accum.values()),wallSeconds=time.perf_counter()-wall,
        accountStop=enrollment.BLOCKED.is_set(),model=manifest["model"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["freeze","run"])
    p.add_argument("output",type=Path)
    a=p.parse_args()
    out=a.output.resolve()
    if out==ROOT/"artifacts" or not out.is_relative_to(ROOT/"artifacts"):
        p.error("Use a new directory under artifacts.")
    (freeze if a.action=="freeze" else experiment)(out)
