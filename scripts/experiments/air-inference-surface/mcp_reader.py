"""Read-only STDIO MCP transport for the synthetic C# or AIR workspace."""
import json
from pathlib import Path
import sys
import time

SCOPES={"policies","consumers","reports"}
EXTENSIONS={".cs",".json"}
TOOLS=[
    {"name":"search","description":"Find a literal in source files in one workspace folder. Returns relative paths.",
     "inputSchema":{"type":"object","required":["folder","literal"],"additionalProperties":False,
       "properties":{"folder":{"type":"string","enum":sorted(SCOPES)},"literal":{"type":"string"}}}},
    {"name":"read","description":"Read one workspace source file using a path returned by search.",
     "inputSchema":{"type":"object","required":["path"],"additionalProperties":False,
       "properties":{"path":{"type":"string"}}}},
]
for tool in TOOLS:
    tool["annotations"]=dict(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)


def content(root,path):
    selected=(root/path).resolve()
    if not selected.is_relative_to(root) or selected.suffix not in EXTENSIONS or not selected.is_file():
        raise ValueError("Path is outside the staged source files")
    with selected.open("rb") as handle:
        data=handle.read(8193)
    if len(data)>8192:
        raise ValueError("Source exceeds the per-file limit")
    return data.decode("utf8")


def invoke(root,name,args):
    if name=="read" and set(args)=={"path"} and type(args["path"]) is str and len(args["path"])<=128:
        return content(root,args["path"])
    if name=="search" and set(args)=={"folder","literal"}:
        folder,literal=args["folder"],args["literal"]
        if folder not in SCOPES or type(literal) is not str or not 1<=len(literal)<=128:
            raise ValueError("Invalid search arguments")
        bucket=(root/folder).resolve()
        if not bucket.is_relative_to(root) or not bucket.is_dir():
            raise ValueError("Missing staged folder")
        candidates=sorted(p for p in bucket.iterdir() if p.is_file() and p.suffix in EXTENSIONS)
        if len(candidates)>120:
            raise ValueError("Too many files in the staged folder")
        paths=[p.relative_to(root).as_posix() for p in candidates]
        return json.dumps([p for p in paths if literal in content(root,p)],separators=(",",":"))
    raise ValueError("Unknown tool or malformed arguments")


def serve(root,log):
    for line in sys.stdin.buffer:
        message=json.loads(line)
        method=message.get("method")
        if "id" not in message:
            continue
        params=message.get("params",{})
        error=None
        if method=="initialize":
            result=dict(protocolVersion=params.get("protocolVersion","2024-11-05"),capabilities={"tools":{}},
                        serverInfo={"name":"quote_reader","version":"1.0"})
        elif method=="tools/list":
            result=dict(tools=TOOLS)
        elif method=="tools/call":
            start=time.perf_counter()
            name,args=params.get("name"),params.get("arguments",{})
            try:
                answer=invoke(root,name,args)
                failed=False
            except (OSError,ValueError,TypeError,KeyError) as failure:
                answer=str(failure)
                failed=True
            with log.open("a",encoding="utf8",newline="\n") as handle:
                handle.write(json.dumps(dict(tool=name,arguments=args,output=answer,outputBytes=len(answer.encode()),
                                             seconds=time.perf_counter()-start,failed=failed),ensure_ascii=False)+"\n")
            result=dict(content=[dict(type="text",text=answer)],isError=failed)
        elif method=="ping":
            result={}
        else:
            error=dict(code=-32601,message="Method not implemented")
        reply=dict(jsonrpc="2.0",id=message["id"])
        reply.update(error=error) if error else reply.update(result=result)
        sys.stdout.buffer.write((json.dumps(reply,ensure_ascii=False)+"\n").encode())
        sys.stdout.buffer.flush()


if __name__=="__main__":
    if len(sys.argv)!=3:
        raise SystemExit(2)
    serve(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
