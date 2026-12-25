"""Freeze and run distinct Codex CLI study threads. Use only existing ChatGPT login."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Event
import time

from protocol import ROOT, HERE, ARMS, FLAGS, MODEL, prompt, schedule, read, sha, write
from harness import AIR, RUNNER, ENV, ISOLATION, prep, score, record, air

BLOCKED = Event()
CREDENTIAL_OVERRIDES = ("OPENAI_API_KEY","CODEX_API_KEY","AZURE_OPENAI_API_KEY","OPENAI_BASE_URL","OPENAI_API_BASE")
RUN_SUBDIR = "trials"


def freeze(base):
    base.mkdir(parents=True)
    prep(base)
    freeze_paths = list(HERE.glob("*.py")) + list((ROOT/"specs/008-library-economics").glob("*.md"))
    freeze_paths += [AIR,ISOLATION,RUNNER/"AIRSharp.SandboxRunner.dll",AIR.with_name("air.dll")]
    freeze_paths += list(AIR.parent.glob("AIRSharp*.dll"))
    freeze_paths += list(base.glob("*-oracle.json")) + list(base.glob("*-cli.json")) + list(base.glob("*.contract.json"))
    freeze_paths += list((base/"feed").glob("*.nupkg")) + list((base/"assets").glob("*"))
    freeze_paths += [base/"library.air.json",base/"NuGet.Config",base/"template-A/packages.lock.json",
                     base/"template-B/packages.lock.json"]
    for row in schedule():
        path = base/"prompts"/f"{row['id']}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text(prompt(row["arm"],row["task"],"new"),encoding="utf8",newline="\n")
        freeze_paths.append(path)
    write(base/"protocol.json",dict(revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        model=MODEL,reasoningEffort="low",flags=FLAGS,frozenAt=datetime.now(UTC).isoformat(),
        version=subprocess.check_output(["codex","--version"],text=True).strip(), schedule=schedule(),
        locks={p.relative_to(ROOT).as_posix():sha(p) for p in freeze_paths}))


def clean(text):
    return re.sub(r"(?:sk-[a-zA-Z0-9_-]{16,}|Bearer [A-Za-z0-9._-]+)","[REDACTED]",text)


def infer(path,text):
    path.mkdir(parents=True)
    prompt_file=path/"prompt.txt"
    prompt_file.write_text(text,encoding="utf8",newline="\n")
    env = {k:v for k,v in os.environ.items() if k not in CREDENTIAL_OVERRIDES}
    start = time.perf_counter()
    utc = datetime.now(UTC).isoformat()
    with tempfile.TemporaryDirectory(prefix="airsharp-economics-") as scratch:
        try:
            run = subprocess.run([shutil.which("codex"),*FLAGS,"--cd",scratch,"-"],cwd=scratch,env=env,
                input=prompt_file.read_bytes(),capture_output=True,timeout=180)
            code,raw,err=run.returncode,run.stdout,run.stderr
        except subprocess.TimeoutExpired as exc:
            code,raw,err=124,exc.stdout or b"",exc.stderr or b""
    thread, usage, messages, events, tools = None,None,[],[],[]
    for line in raw.splitlines():
        try:
            event=json.loads(line)
        except (ValueError,UnicodeDecodeError):
            continue
        kind=event.get("type")
        item=event.get("item",{})
        if kind=="thread.started":
            thread=event.get("thread_id")
            events.append(dict(type=kind,thread_id=thread))
        elif kind in ("turn.started","turn.completed","turn.failed","error"):
            usage=event.get("usage",usage)
            events.append(dict(type=kind,usage=event.get("usage"),error=clean(str(event.get("error") or event.get("message") or ""))))
        elif kind=="item.completed" and item.get("type")=="agent_message":
            messages.append(item.get("text",""))
            events.append(dict(type=kind,item_type="agent_message",message=len(messages)))
        elif kind in ("item.started","item.completed") and item.get("type") not in ("reasoning","plan","todo_list"):
            tools.append(item.get("type"))
            events.append(dict(type=kind,item_type=item.get("type")))
    stderr=clean(err.decode("utf8","replace"))
    problem=" ".join(e.get("error","") for e in events)+" "+stderr
    blocked=code!=0 and bool(re.search(r"usage limit|rate limit|quota|not logged in|not authenticated|access to model|model.*(unsupported|unavailable)|\b(?:401|429)\b",problem,re.I))
    if blocked:
        BLOCKED.set()
    response=messages[-1] if messages else None
    answer=path/"response.txt"
    if messages:
        answer.write_bytes(response.encode("utf8"))
    write(path/"visible-messages.json",messages)
    write(path/"session-events.json",events)
    (path/"stderr.txt").write_text(stderr,encoding="utf8")
    summary=dict(model=MODEL,reasoningEffort="low",exit=code,threadId=thread,usage=usage,startedAt=utc,
                 seconds=time.perf_counter()-start,messages=len(messages),unexpectedTools=tools,
                 promptSha256=sha(prompt_file),responseSha256=sha(answer) if answer.exists() else None,accountStop=blocked)
    write(path/"inference.json",summary)
    return response,summary


def phase(base,trial,stage,baseline=None):
    target=base/RUN_SUBDIR/trial["id"]/stage
    history=[]
    baseline_text=baseline.read_text(encoding="utf8") if baseline else None
    prior_response=None
    failure=None
    for number in (1,2):
        if BLOCKED.is_set():
            break
        path=target/f"try-{number}"
        first = base/"prompts"/f"{trial['id']}.txt"
        text=first.read_text(encoding="utf8") if stage=="new" and number==1 else prompt(trial["arm"],trial["task"],stage,
            baseline_text, (failure+"\n직전 답안\n"+(prior_response or "")) if failure else None)
        prior_response,model=infer(path,text)
        if model["exit"] or not model["threadId"] or not prior_response or model["unexpectedTools"] or model["messages"]!=1:
            verdict=dict(passed=False,failure="inference or output protocol",seconds=0)
        else:
            verdict=score(base,path,prior_response,trial,stage)
        evidence=dict(tryNumber=number,inference=model,verification=verdict,
                      path=path.relative_to(ROOT).as_posix())
        write(path/"score.json",verdict)
        history.append(evidence)
        print(f"{trial['id']} {stage} #{number}: {verdict.get('failure','pass')} {verdict.get('matches','')}",flush=True)
        if verdict["passed"]:
            break
        failure = verdict["failure"]
    passed=bool(history and history[-1]["verification"]["passed"])
    return dict(stage=stage,passed=passed,attempts=history,
                acceptedFile=(history[-1]["path"]+"/response.txt") if passed else None)


def evaluate(base,workers):
    protocol=read(base/"protocol.json")
    if any(sha(ROOT/name)!=digest for name,digest in protocol["locks"].items()):
        raise RuntimeError("A frozen program or protocol input changed.")
    if (base/RUN_SUBDIR).exists():
        raise ValueError("Use a fresh directory for independent threads.")
    trials=protocol["schedule"]
    wall=time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        initial=list(executor.map(lambda trial:phase(base,trial,"new"),trials))
        write(base/"initial.json",[dict(**t,new=r) for t,r in zip(trials,initial,strict=True)])
        edits=list(executor.map(lambda args: phase(base,args[0],"edit",ROOT/args[1]["acceptedFile"])
                if args[1]["passed"] else dict(stage="edit",passed=False,attempts=[],skipped="no accepted original"),
                zip(trials,initial,strict=True)))
    rows=[dict(**t,new=n,edit=e) for t,n,e in zip(trials,initial,edits,strict=True)]
    write(base/"results.json",dict(protocol=protocol["frozenAt"],model=MODEL,workers=workers,
                                  accountStop=BLOCKED.is_set(),wallSeconds=time.perf_counter()-wall,rows=rows))
    if any(sha(ROOT/name)!=digest for name,digest in protocol["locks"].items()):
        raise RuntimeError("An archived source was modified during trials.")


def wasm_probe(base):
    result=read(base/"results.json")
    rows=[]
    for arm in "CDE":
        took=next((r for r in result["rows"] if r["arm"]==arm and r["edit"]["passed"]),None)
        if took is None:
            continue
        trial=ROOT/Path(took["edit"]["acceptedFile"]).parent
        contract=base/("linked.contract.json" if arm in "DE" else "direct.contract.json")
        tests=base/f"{took['task']}-edit-cli.json"
        output=base/"wasm-extra"/arm
        output.parent.mkdir(exist_ok=True)
        start=time.perf_counter()
        observation=record(output.with_suffix(".json"),air("conformance-wasm",trial/"candidate.air.json",contract,
            "--cases",tests,"--approved-cases-sha256",sha(tests),"--compare-with","reference","--out",output))
        rows.append(dict(trial=took["id"],arm=arm,additionalModelTokens=0,seconds=time.perf_counter()-start,
            exit=observation["exit"],observations=len(read(output/"conformance.json")["cases"]) if not observation["exit"] else 0))
    write(base/"wasm-extra.json",rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["freeze","run","wasm"])
    parser.add_argument("folder",type=Path)
    parser.add_argument("--workers",type=int,default=5)
    args=parser.parse_args()
    base=args.folder.resolve()
    if not base.is_relative_to(ROOT/"artifacts") or base==ROOT/"artifacts":
        parser.error("Choose a study directory under the repository artifacts.")
    if args.action=="freeze":
        freeze(base)
    elif args.action=="run":
        evaluate(base,args.workers)
    else:
        wasm_probe(base)
