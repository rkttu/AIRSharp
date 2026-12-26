"""Run existing-login Codex turns, preserving only visible answers and usage."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from protocol015 import BLOCKED, FLAGS, MODEL, SCHEMA, clean, now, write

PRIVATE_ENV=("OPENAI_API_KEY","CODEX_API_KEY","AZURE_OPENAI_API_KEY","OPENAI_BASE_URL","OPENAI_API_BASE")


def invoke(path,workspace,text,structured,persist=False,resume=None,schema=SCHEMA):
    path.mkdir(parents=True)
    (path/"prompt.txt").write_text(text,encoding="utf8",newline="\n")
    names=list(FLAGS)
    if persist or resume:
        names.remove("--ephemeral")
    if structured:
        shape=path/"schema.json"
        write(shape,schema)
        names.extend(["--output-schema",str(shape.resolve())])
    names.extend(["--cd",str(workspace)])
    if resume:
        names.extend(["resume",resume])
    names.append("-")
    start=time.perf_counter()
    stamp=now()
    env={k:v for k,v in os.environ.items() if k not in PRIVATE_ENV}
    try:
        proc=subprocess.run([shutil.which("codex"),*names],cwd=workspace,env=env,input=text.encode(),
                            capture_output=True,timeout=180)
        code,lines,error=proc.returncode,proc.stdout,proc.stderr
    except subprocess.TimeoutExpired as e:
        code,lines,error=124,e.stdout or b"",e.stderr or b""
    seconds=time.perf_counter()-start
    thread,usage,finished=None,None,0
    traces,answers,tools=[],[],[]
    for line in lines.splitlines():
        try:
            event=json.loads(line)
        except (ValueError,UnicodeDecodeError):
            continue
        kind=event.get("type")
        item=event.get("item",{})
        if kind=="thread.started":
            thread=event.get("thread_id")
            traces.append(dict(type=kind,threadId=thread))
        elif kind in ("turn.completed","turn.failed","turn.started","error"):
            finished+=kind=="turn.completed"
            usage=event.get("usage",usage)
            traces.append(dict(type=kind,usage=event.get("usage"),
                error=clean(str(event.get("error") or event.get("message") or ""))))
        elif kind=="item.completed":
            if item.get("type")=="agent_message":
                answers.append(clean(item.get("text","")))
            elif item.get("type") not in ("reasoning","plan","todo_list"):
                tools.append(item.get("type"))
    stderr=clean(error.decode("utf8","replace"))
    trouble=" ".join(item.get("error","") for item in traces)+" "+stderr
    stop=code!=0 and bool(re.search(r"usage limit|rate limit|quota|not logged in|not authenticated|access to model|model.*(unsupported|unavailable)|\b(?:401|429)\b",trouble,re.I))
    if stop:
        BLOCKED.set()
    reply=answers[-1] if answers else None
    if reply is not None:
        (path/"response.txt").write_text(reply,encoding="utf8",newline="\n")
    (path/"stderr.txt").write_text(stderr,encoding="utf8",newline="\n")
    meta=dict(model=MODEL,reasoningEffort="low",seconds=seconds,startedAt=stamp,usage=usage,exit=code,
              threadId=thread,requestedResume=resume,completedTurns=finished,tools=tools,
              structured=structured,persistent=persist or bool(resume),accountStop=stop,inputBytes=len(text.encode()),
              visibleBytes=len(reply.encode()) if reply is not None else None)
    write(path/"codex.json",meta)
    write(path/"session-events.json",traces)
    return reply,meta


def evidence(meta):
    return meta["exit"] == 0 and meta["completedTurns"] == 1 and bool(meta["threadId"]) and not meta["tools"] and (
            not meta["requestedResume"] or meta["requestedResume"] == meta["threadId"])


def controls(path):
    path.mkdir(parents=True)
    value={"commands":[{"id":"cash-rounding","implementation":"739","forward":["cash","issued"],"select":"callers"}]}
    phrase="Return this exact JSON object. "+json.dumps(value,separators=(",",":"))
    rows=[]
    for repeat in (1,2,3):
        for setting in ((True,False) if repeat%2 else (False,True)):
            if BLOCKED.is_set():
                break
            with TemporaryDirectory(prefix="air-015-control-") as place:
                raw,details=invoke(path/f"r{repeat}-{setting}",Path(place),phrase,setting)
            try:
                ok=json.loads(raw)==value and evidence(details)
            except (ValueError,TypeError):
                ok=False
            rows.append(dict(repeat=repeat,structured=setting,ok=ok,turn=details))
    write(path/"minimal.json",rows)
    if BLOCKED.is_set():
        return False
    with TemporaryDirectory(prefix="air-015-resume-") as place:
        workspace=Path(place)
        raw,a=invoke(path/"resume/start",workspace,phrase,True,persist=True)
        if not evidence(a):
            write(path/"resume.json",dict(ok=False,first=a))
            return False
        again,b=invoke(path/"resume/next",workspace,
            "Return precisely the JSON object in your immediately preceding answer, keeping its implementation string.",True,
            resume=a["threadId"])
    try:
        ok=evidence(b) and json.loads(raw)==json.loads(again)==value
    except (ValueError,TypeError):
        ok=False
    write(path/"resume.json",dict(ok=ok,first=a,second=b))
    print("Minimal control:",sum(r["ok"] for r in rows),"/",len(rows),"resume:",ok,flush=True)
    return ok


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("artifact",type=Path)
    args=cli.parse_args()
    raise SystemExit(0 if controls(args.artifact.resolve()) else 1)
