"""Run the frozen direct Responses cohort with a local spend and request journal."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from protocol015 import LABELS, ROOT, STEPS, now, read, sha, write
from baseline import verify_locks
from gate015 import freeze, stage1, stage2
from responses015 import MAX_INPUT, MAX_OUTPUT, MAX_REQUESTS, URL, estimate, normalized_usage, plan
from study015 import decode
from surface import prepare

COUNT_ENDPOINT=URL+"/input_tokens"
MODEL_RATES={"input":"2.00","read":"0.10","write30m":"2.50","output":"10.00"}
APPROVED=D("15")
MILLION=D(1_000_000)
RESERVED_RESPONSE=(MAX_INPUT*D(MODEL_RATES["write30m"])+MAX_OUTPUT*D(MODEL_RATES["output"]))/MILLION
RESERVED_COUNTER=MAX_INPUT*D(MODEL_RATES["write30m"])/MILLION
RESERVED_COHORT=MAX_REQUESTS*(RESERVED_RESPONSE+RESERVED_COUNTER)
PRICING="https://developers.openai.com/api/docs/models/gpt-6.2-sol"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None


class TransportError(ValueError):
    def __init__(self,status,code=None,param=None):
        super().__init__(str(status))
        self.status=status
        self.code=code
        self.param=param


def safe_error(error,key):
    try:
        doc=json.load(error)
        details=doc.get("error") or {}
    except (ValueError,AttributeError):
        return None,None
    def field(name):
        v=details.get(name)
        if type(v) is str and len(v)<100 and all(c.isalnum() or c in "_.[]-" for c in v) and key not in v:
            return v
        return None
    return field("code"),field("param")


def transport_for(key):
    client=build_opener(NoRedirect())
    def send(url,payload):
        if url not in (URL,COUNT_ENDPOINT):
            raise ValueError("Unregistered destination")
        request=Request(url,data=json.dumps(payload,ensure_ascii=False).encode("utf8"),
                        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
        try:
            with client.open(request,timeout=120) as response:
                raw=response.read(1024*1024+1)
                if len(raw)>1024*1024 or key.encode() in raw:
                    raise TransportError("invalid-or-excessive-reply")
                return json.loads(raw)
        except HTTPError as error:
            code,param=safe_error(error,key)
            raise TransportError(error.code,code,param) from None
        except (URLError,OSError,TimeoutError,ValueError) as error:
            if isinstance(error,TransportError):
                raise
            raise TransportError("transport-or-decode") from None
    return send


class Meter:
    def __init__(self,root,transport):
        if RESERVED_COHORT>APPROVED:
            raise ValueError("The frozen work exceeds the authorization")
        self.root=root
        self.transport=transport
        self.count=0
        self.generated=0
        self.estimated=D(0)
        self.halt=None
        self.keys=set()

    def event(self,request,attempt,route,kind):
        with (self.root/"request-journal.jsonl").open("a",encoding="utf8",newline="\n") as handle:
            handle.write(json.dumps(dict(id=request,attempt=attempt,route=route,event=kind,at=now(),
                counters=self.count,generated=self.generated,
                reservedUSD=str(self.count*RESERVED_COUNTER+self.generated*RESERVED_RESPONSE)))+"\n")
            handle.flush()
            os.fsync(handle.fileno())

    def send(self,row,attempt):
        id_=row["id"]
        identity=(id_,attempt)
        by_type=2 if row["treatment"]=="batched-work" else 1
        if self.halt or identity in self.keys or not 1<=attempt<=by_type or self.count>=MAX_REQUESTS or self.generated>=MAX_REQUESTS:
            raise ValueError("The request, retry or authorization journal rejected this call")
        self.keys.add(identity)
        target=self.root/"trials"/id_/f"attempt-{attempt}"
        target.mkdir(parents=True)
        body=row["payload"]
        if (body["max_output_tokens"]!=MAX_OUTPUT or body["service_tier"]!="default"
                or body["prompt_cache_options"]!={"mode":"explicit","ttl":"30m"} or body["tools"]
                or len(json.dumps(body,ensure_ascii=False).encode())>MAX_INPUT):
            raise ValueError("The frozen request extents or billing configuration were exceeded")
        receipt=dict(id=id_,attempt=attempt,media="responses-api",startedAt=now(),responseSent=False)
        overall=time.perf_counter()
        phase="count"
        try:
            count_fields=("model","input","instructions","tools","text","reasoning")
            count_payload={k:body[k] for k in count_fields if k in body}
            self.count+=1
            self.event(id_,attempt,"input_tokens","sent")
            start=time.perf_counter()
            size=self.transport(COUNT_ENDPOINT,count_payload)["input_tokens"]
            receipt["countSeconds"]=time.perf_counter()-start
            receipt["preflightInput"]=size
            if type(size) is not int or not 0<size<=MAX_INPUT:
                self.halt="input-cap"
                raise TransportError("count-cap")
            reserved=D(size)*D(MODEL_RATES["write30m"])/MILLION+MAX_OUTPUT*D(MODEL_RATES["output"])/MILLION
            if self.estimated+reserved>APPROVED or self.count*RESERVED_COUNTER+(self.generated+1)*RESERVED_RESPONSE>APPROVED:
                self.halt="spend-cap"
                raise TransportError("spend-cap")
            phase="generation"
            self.generated+=1
            receipt.update(responseSent=True,plannedResponseMaxUSD=str(reserved))
            self.event(id_,attempt,"responses","sent")
            start=time.perf_counter()
            response=self.transport(URL,body)
            receipt["generationSeconds"]=time.perf_counter()-start
            use=normalized_usage(response)
            charge=estimate(use)
            self.estimated+=charge
            receipt.update(responseId=response.get("id"),model=response.get("model"),
                serviceTier=response.get("service_tier"),status=response.get("status"),
                reason=(response.get("incomplete_details") or {}).get("reason"),usage=use,estimatedUSD=str(charge))
            if use["input_tokens"]>MAX_INPUT or use["output_tokens"]>MAX_OUTPUT or self.estimated>APPROVED:
                self.halt="observed-cap"
                raise TransportError("observed-cap")
            pieces=[p["text"] for m in response.get("output",[]) if m.get("type")=="message"
                    for p in m.get("content",[]) if p.get("type")=="output_text"]
            output="".join(pieces)
            (target/"response.txt").write_text(output,encoding="utf8",newline="\n")
        except (KeyError,ValueError,TypeError) as error:
            if isinstance(error,TransportError):
                receipt.update(error=error.status,phase=phase,providerCode=error.code,providerParam=error.param)
                if error.status in (400,401,403,404,429):
                    self.halt=f"http-{error.status}"
            else:
                receipt.update(error="invalid-provider-receipt",phase=phase)
                self.halt="invalid-provider-receipt"
        receipt["apiSeconds"]=time.perf_counter()-overall
        self.event(id_,attempt,phase,"recorded")
        write(target/"api.json",receipt)
        print(id_,attempt,receipt.get("status"),receipt.get("error"),receipt.get("providerCode"),flush=True)
        return receipt


def validate(original,root,row,receipt,profiles,index,builder):
    target=root/"trials"/row["id"]/f"attempt-{receipt['attempt']}"
    result=dict(id=row["id"],attempt=receipt["attempt"],ok=False,stages=[])
    started=time.perf_counter()
    try:
        if receipt.get("error") or receipt.get("status")!="completed":
            raise ValueError("Responses output is incomplete or unavailable")
        output=(target/"response.txt").read_text(encoding="utf8")
        if row["treatment"]=="minimum":
            if json.loads(output)!={"commands":[]}:
                raise ValueError("Minimal control did not return its registered empty commands")
        else:
            size=row["size"]
            spec=dict(label=LABELS[size],scale=size,mode="index")
            context,scope,_=prepare(original,spec["label"],index)
            commands=decode(output,STEPS,scope,result)
            write(target/"commands.json",commands)
            prior,following=(target/stage for stage in STEPS)
            first={}
            result["stages"].append(first)
            stage1(original,spec,profiles,context["policy"],scope,commands[0],prior,builder,first)
            first.update(stage=STEPS[0],ok=True)
            second={}
            result["stages"].append(second)
            stage2(original,root,spec,profiles,context["policy"],scope,commands[1],prior,following,builder,second)
            second.update(stage=STEPS[1],ok=True)
        result["ok"]=True
    except (OSError,ValueError,KeyError,TypeError) as error:
        result["reason"]=str(error)[:220]
    result["seconds"]=time.perf_counter()-started
    result["queueSeconds"]=sum(stage.get("queueSeconds",0) for stage in result["stages"])
    write(target/"validation.json",result)
    return result


def verify_plan(docket):
    if docket!=plan() or len(docket)!=18 or len({r["id"] for r in docket})!=18:
        raise ValueError("The request is outside the committed preregistration")
    if sum(r["treatment"]=="minimum" for r in docket)!=6 or RESERVED_COHORT>APPROVED:
        raise ValueError("The controls or spend budget differ")


def run(original,root,transport):
    if not root.is_relative_to(ROOT/"artifacts") or root.is_relative_to(original):
        raise ValueError("Use a new artifact path")
    docket=read(ROOT/"docs/evidence/air-amortization015/direct-api-plan.json")
    verify_plan(docket)
    root.mkdir(parents=True)
    profiles=freeze(original,root)
    locked=read(root/"inputs.json")
    source=ROOT/"docs/evidence/air-amortization015/inputs.json"
    if locked["frozen"]!=read(source)["frozen"]:
        raise ValueError("The Codex comparison oracle changed")
    write(root/"protocol.json",dict(startedAt=now(),ratesUSDPerMillion=MODEL_RATES,source=PRICING,
          minimum=6,work=12,maxRetries=12,maxResponses=30,maxCounters=30,approvedUSD=str(APPROVED),
          generationCeilingUSD=str(MAX_REQUESTS*RESERVED_RESPONSE),counterContingencyUSD=str(MAX_REQUESTS*RESERVED_COUNTER),
          combinedReserveUSD=str(RESERVED_COHORT),planSha256=sha(ROOT/"docs/evidence/air-amortization015/direct-api-plan.json")))
    journal=Meter(root,transport)
    start=time.perf_counter()
    results=[dict(job={k:v for k,v in row.items() if k!="payload"},attempts=[]) for row in docket]
    with ThreadPoolExecutor(max_workers=8) as builder,ThreadPoolExecutor(max_workers=2) as validators:
        futures=[]
        for row,item in zip(docket,results,strict=True):
            if journal.halt:
                break
            receipt=journal.send(row,1)
            future=validators.submit(validate,original,root,row,receipt,profiles,locked["index"],builder)
            futures.append((row,item,receipt,future))
        for row,item,receipt,future in futures:
            proof=future.result()
            item["attempts"].append(dict(api=receipt,validation=proof))
            if row["treatment"]=="batched-work" and not proof["ok"] and not journal.halt:
                second=journal.send(row,2)
                retried=validate(original,root,row,second,profiles,locked["index"],builder)
                item["attempts"].append(dict(api=second,validation=retried))
    verify_locks(original)
    for path,stamp in locked["frozen"].items():
        if sha(root/path)!=stamp:
            raise ValueError("The direct comparison fixture changed")
    write(root/"ledger.json",dict(rows=results,halt=journal.halt,countRequests=journal.count,responseRequests=journal.generated,
          observedEstimateUSD=str(journal.estimated),reservedUSD=str(journal.count*RESERVED_COUNTER+
              journal.generated*RESERVED_RESPONSE),seconds=time.perf_counter()-start))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("original",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--approved",action="store_true")
    a=cli.parse_args()
    key=os.environ.pop("OPENAI_API_KEY",None)
    if not a.approved or not key or not key.strip():
        cli.error("Require authorized direct execution and a project key in the child process")
    run(a.original.resolve(),a.output.resolve(),transport_for(key))
