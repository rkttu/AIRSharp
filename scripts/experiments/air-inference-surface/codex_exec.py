"""One Codex CLI turn with measured events, account-only auth and immutable inputs."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread
import time

from common import BLOCKED, FLAGS, MODEL, clean, now, read, sha, write

SCHEMA = dict(type="object", additionalProperties=False,
    required=["policy","implementation","forward","select"],
    properties=dict(policy=dict(type="string"),implementation=dict(type="string"),
        forward=dict(type="array",items=dict(type="string")),
        select=dict(anyOf=[dict(type="string"),dict(type="array",items=dict(type="string"))])))
BOUND_SCHEMA = dict(SCHEMA,required=[key for key in SCHEMA["required"] if key!="policy"],
                    properties={key:value for key,value in SCHEMA["properties"].items() if key!="policy"})
OVERRIDES = {"OPENAI_API_KEY","CODEX_API_KEY","AZURE_OPENAI_API_KEY","OPENAI_BASE_URL","OPENAI_API_BASE"}
SHELL_FLAG = FLAGS.index("shell_tool")-1


def flags(shell):
    configured=list(FLAGS)
    configured[SHELL_FLAG]="--enable" if shell else "--disable"
    return configured


def collect(proc,start,rows):
    for line in iter(proc.stdout.readline,b""):
        try:
            event=json.loads(line)
        except (ValueError,UnicodeDecodeError):
            continue
        rows.append((time.perf_counter()-start,event))


def ask(path,prompt,shell,source=None,mcp=False,schema=SCHEMA):
    path.mkdir(parents=True)
    (path/"prompt.txt").write_text(prompt,encoding="utf8",newline="\n")
    write(path/"response-schema.json",schema)
    env={k:v for k,v in os.environ.items() if k not in OVERRIDES}
    link=Path(env["LOCALAPPDATA"])/"Microsoft/WinGet/Links"
    if (link/"rg.exe").exists():
        env["PATH"]=str(link)+os.pathsep+env["PATH"]
    start_all=time.perf_counter()
    setup=0
    before={}
    with TemporaryDirectory(prefix="quote-surface-") as directory, TemporaryFile() as errors:
        scratch=Path(directory)
        if source:
            shutil.copytree(source,scratch/"src")
            before={p.relative_to(scratch):sha(p) for p in (scratch/"src").rglob("*") if p.is_file()}
        configured=flags(shell)
        if mcp:
            server=Path(__file__).with_name("mcp_reader.py")
            tool_log=(path/"mcp-tools.jsonl").resolve()
            tool_args=["-B",str(server),str(scratch/"src"),str(tool_log)]
            configured.extend(["-c","mcp_servers.quote_reader.command="+json.dumps(sys.executable),
                               "-c","mcp_servers.quote_reader.args="+json.dumps(tool_args),
                               "-c","mcp_servers.quote_reader.required=true",
                               "-c",'mcp_servers.quote_reader.default_tools_approval_mode="writes"'])
        args=[shutil.which("codex"),*configured,"--output-schema",str((path/"response-schema.json").resolve()),
              "--cd",str(scratch),"-"]
        setup=time.perf_counter()-start_all
        events=[]
        start=time.perf_counter()
        launched=now()
        with subprocess.Popen(args,cwd=scratch,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors) as proc:
            worker=Thread(target=collect,args=(proc,start,events),daemon=True)
            worker.start()
            try:
                proc.stdin.write(prompt.encode())
            except BrokenPipeError:
                pass
            finally:
                proc.stdin.close()
            try:
                exit_code=proc.wait(timeout=180)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                exit_code=124
            worker.join(timeout=5)
        seconds=time.perf_counter()-start
        source_ok=all((scratch/rel).is_file() and sha(scratch/rel)==expected for rel,expected in before.items())
        if source:
            source_ok=source_ok and {p.relative_to(scratch) for p in (scratch/"src").rglob("*") if p.is_file()}==set(before)
        errors.seek(0)
        stderr=clean(errors.read().decode("utf8","replace"))
    messages,receipts,tools=[],[],[]
    started={}
    thread,usage,completed=None,None,0
    for elapsed,event in events:
        kind=event.get("type")
        if kind=="thread.started":
            thread=event["thread_id"]
            receipts.append(dict(type=kind,seconds=elapsed,threadId=thread))
        elif kind in ("turn.completed","turn.failed","turn.started","error"):
            completed+=kind=="turn.completed"
            usage=event.get("usage",usage)
            receipts.append(dict(type=kind,seconds=elapsed,usage=event.get("usage"),
                                 problem=clean(str(event.get("error") or event.get("message") or ""))))
        elif kind in ("item.started","item.completed"):
            item=event.get("item",{})
            if item.get("type")=="agent_message" and kind=="item.completed":
                messages.append(clean(item.get("text","")))
            elif item.get("type")=="command_execution":
                if kind=="item.started":
                    started[item["id"]]=elapsed
                else:
                    output=clean(item.get("aggregated_output","") or "")
                    tools.append(dict(kind="command_execution",command=clean(item.get("command","") or ""),output=output,
                                      outputBytes=len(output.encode()),exit=item.get("exit_code"),
                                      seconds=max(0,elapsed-started.get(item["id"],elapsed))))
            elif item.get("type")=="mcp_tool_call" and kind=="item.completed" and mcp:
                receipts.append(dict(type="mcp_tool_call",seconds=elapsed,server=item.get("server"),tool=item.get("tool")))
            elif kind=="item.completed" and item.get("type") not in ("agent_message","reasoning","plan","todo_list"):
                tools.append(dict(kind=item.get("type"),outputBytes=0,seconds=0,exit=None))
    if mcp and tool_log.is_file():
        for line in tool_log.read_text(encoding="utf8").splitlines():
            proof=json.loads(line)
            tools.append(dict(kind="mcp_tool_call",tool=proof["tool"],arguments=proof["arguments"],
                              output=proof["output"],outputBytes=proof["outputBytes"],
                              seconds=proof["seconds"],exit=1 if proof["failed"] else 0))
    problem=" ".join(t.get("problem","") for t in receipts)+" "+stderr
    stop=exit_code!=0 and bool(re.search(r"usage limit|rate limit|quota|not logged in|not authenticated|access to model|model.*(unsupported|unavailable)|\b(?:401|429)\b",problem,re.I))
    if stop:
        BLOCKED.set()
    answer=messages[-1] if messages else None
    if answer is not None:
        (path/"response.txt").write_text(answer,encoding="utf8",newline="\n")
    (path/"stderr.txt").write_text(stderr,encoding="utf8",newline="\n")
    attrs=dict(model=MODEL,reasoningEffort="low",shell=shell,mcp=mcp,startedAt=launched,exit=exit_code,threadId=thread,
               completedTurns=completed,seconds=seconds,usage=usage,accountStop=stop,sourceUnchanged=source_ok,
               workspaceSetupSeconds=setup,workspaceFiles=len(before),promptBytes=len(prompt.encode()),
               schemaBytes=(path/"response-schema.json").stat().st_size,messages=len(messages),
               toolCalls=len(tools),toolOutputBytes=sum(t["outputBytes"] for t in tools),
               toolSeconds=sum(t["seconds"] for t in tools))
    write(path/"inference.json",attrs)
    write(path/"session-events.json",dict(turn=receipts,tools=tools))
    return answer,attrs,tools
