"""Package a real QuoteDesk host and verify the approved policy over its HTTP interface."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.request import Request, urlopen

from prepare import ROOT, ORIGINAL, SAMPLE_PATH, quotation, read, save
from air_policy import digest

HOST=ROOT/"artifacts/structured-maintenance-011-host"
UI=ROOT/"samples/quote-app-study/Ui"


def install_pricing(app, candidate, through=3):
    for version in range(1,through+1):
        source=ORIGINAL/f"pricing/v{version}/compiled/module.dll" if version<3 else candidate
        dest=app/f"pricing/v{version}"
        dest.mkdir(parents=True)
        shutil.copyfile(source,dest/"module.dll")
        (dest/"module.sha256").write_text(digest(source.read_bytes())+"\n",encoding="utf8")


def package(app, candidate, mode, active=3):
    shutil.copytree(HOST,app)
    install_pricing(app,candidate,active)
    (app/"variant.txt").write_text(mode+"\n",encoding="utf8")
    sample=read(SAMPLE_PATH)["sample"]
    save(app/"sample.json",{**sample,"policy":active})
    path=app/"wwwroot/index.html"
    raw=(UI/mode/"policy2.html").read_text(encoding="utf-8")
    if raw.count("const NEW_POLICY = 2;")!=1:
        raise RuntimeError("Expected one active policy selection in the original UI.")
    path.write_text(raw.replace("const NEW_POLICY = 2;",f"const NEW_POLICY = {active};"),encoding="utf8",newline="\n")


def verify_host(cases, dll, work):
    with tempfile.TemporaryDirectory(prefix=".quotedesk-",dir=work) as scratch:
        app=Path(scratch)/"app"
        shutil.copytree(HOST,app)
        install_pricing(app,dll)
        (app/"variant.txt").write_text("conversation\n",encoding="utf8")
        save(app/"sample.json",read(SAMPLE_PATH)["sample"])
        with socket.socket() as listener:
            listener.bind(("127.0.0.1",0))
            port=listener.getsockname()[1]
        env=dict(os.environ,AIRSHARP_QUOTE_PORT=str(port),AIRSHARP_QUOTE_NO_BROWSER="1",
                 AIRSHARP_QUOTE_DATA=str(Path(scratch)/"quotes"))
        process=subprocess.Popen([str(app/"QuoteDesk.exe")],cwd=app,env=env,stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            uri=f"http://127.0.0.1:{port}"
            elapsed=time.monotonic()+12
            while True:
                try:
                    with urlopen(uri+"/api/sample",timeout=1) as reply:
                        if reply.status==200:
                            break
                except OSError:
                    if time.monotonic()>=elapsed or process.poll() is not None:
                        raise RuntimeError("The tested QuoteDesk host did not start.")
                    time.sleep(.07)
            results=[]
            for row in cases:
                request=Request(uri+"/api/calculate",json.dumps(row["input"]).encode(),{"Content-Type":"application/json"})
                with urlopen(request,timeout=3) as reply:
                    actual=json.load(reply)
                results.append(dict(id=row["id"],policy=row["input"]["policy"],expected=row["expected"],
                                    observed=actual,passed=actual==row["expected"]))
            return results
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def browser_case(out, core):
    seed=read(SAMPLE_PATH)
    sample={**seed["sample"],"policy":2}
    historic={**sample,"policy":1,"number":"Q-2026-V1"}
    plus={**sample,"items":[*sample["items"],dict(description="추가 검증",unitPrice=1000,quantity=2)]}
    positive=[]
    for one in read(core/"stage-4/host-cases.json"):
        if not one["id"].startswith("tier_"):
            continue
        inp=one["input"]
        positive.append(dict(id=one["id"],changes=dict(policy=3,tier=inp["tier"],coupon=inp["coupon"],
            item=inp["items"][0]["unitPrice"]),expected=one["expected"]))
    for version in (1,2,3):
        positive.append(dict(id=f"sample_v{version}",changes={"policy":version},
                             expected=quotation({**sample,"policy":version},4)))
    save(out,dict(sample=sample,positive=positive,negative=seed["negative"],originalPolicy=2,
                  previousVersion=dict(input=historic,expected=quotation(historic,0)),
                  addedExpected=quotation(plus,0)))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("base",type=Path)
    p.add_argument("dll",type=Path)
    args=p.parse_args()
    base=args.base.resolve()
    for mode in ("conversation","speckit"):
        package(base/"apps"/mode/"prior",args.dll.resolve(),mode,2)
        package(base/"apps"/mode/"current",args.dll.resolve(),mode,3)
    browser_case(base/"browser-cases.json",base)
