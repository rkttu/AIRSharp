"""Explicitly authorized Responses API adapter. Verification uses an offline transport."""
import argparse
from decimal import Decimal as D
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from protocol015 import CONTRACT, MODEL, SCHEMA, SCALES, LABELS, STEPS, task, write

URL="https://api.openai.com/v1/responses"
MAX_REQUESTS=30
MAX_INPUT=8000
MAX_OUTPUT=1024
PLAN_MAX=D(MAX_REQUESTS)*(D(MAX_INPUT)*D("2.50")+D(MAX_OUTPUT)*D("10"))/D(1_000_000)
MINIMUM="Submit only the requested edit JSON. Preserve contract and signed checked arithmetic."


def request_for(text,contract="",cache=False,structured=True):
    inputs=[]
    if contract:
        section=dict(type="input_text",text=contract)
        if cache:
            section["prompt_cache_breakpoint"]={"mode":"explicit"}
        inputs.append(dict(role="developer",content=[section]))
    inputs.append(dict(role="user",content=text))
    args=dict(model=MODEL,reasoning={"effort":"low"},instructions=MINIMUM,input=inputs,
              store=False,tools=[],max_output_tokens=MAX_OUTPUT,service_tier="default",
              prompt_cache_options={"mode":"explicit","ttl":"30m"})
    if structured:
        args["text"]={"format":{"type":"json_schema","name":"approved_air_edits","strict":True,"schema":SCHEMA}}
    return args


def normalized_usage(response):
    use=response["usage"]
    source=use["input_tokens_details"]
    target=use["output_tokens_details"]
    totals=dict(input_tokens=use["input_tokens"],cached_input_tokens=source["cached_tokens"],
            cache_write_input_tokens=source.get("cache_write_tokens",0),
            output_tokens=use["output_tokens"],reasoning_output_tokens=target["reasoning_tokens"])
    if any(type(n) is not int or n<0 for n in totals.values()):
        raise ValueError("Usage fields must be nonnegative integers")
    if totals["cached_input_tokens"]+totals["cache_write_input_tokens"]>totals["input_tokens"] or (
            totals["reasoning_output_tokens"]>totals["output_tokens"]):
        raise ValueError("Overlapping usage")
    return totals


def estimate(use):
    plain=use["input_tokens"]-use["cached_input_tokens"]-use["cache_write_input_tokens"]
    return (D(plain)*D(2)+D(use["cached_input_tokens"])*D("0.10")+
            D(use["cache_write_input_tokens"])*D("2.50")+D(use["output_tokens"])*D(10))/D(1_000_000)


class RequestBudget:
    def __init__(self,limit=MAX_REQUESTS):
        if not 1<=limit<=MAX_REQUESTS:
            raise ValueError("Response limit is outside the registered plan")
        self.limit=limit
        self.calls=0

    def send(self,payload,transport):
        if self.calls>=self.limit or payload["max_output_tokens"]!=MAX_OUTPUT:
            raise ValueError("Request limit exhausted or output cap differs")
        # The counter uses the matching documented formatting inputs. It cannot generate output.
        count_fields=("model","input","instructions","tools","text","reasoning")
        count=transport(URL+"/input_tokens",{k:payload[k] for k in count_fields if k in payload})["input_tokens"]
        if type(count) is not int or not 0<count<=MAX_INPUT:
            raise ValueError("Official counter exceeded the planned input allowance")
        self.calls+=1
        reply=transport(URL,payload)
        use=normalized_usage(reply)
        if use["input_tokens"]>MAX_INPUT or use["output_tokens"]>MAX_OUTPUT:
            raise ValueError("Observed usage exceeded the request planning allowance")
        messages=[part["text"] for item in reply.get("output",[]) if item.get("type")=="message"
                  for part in item.get("content",[]) if part.get("type")=="output_text"]
        return dict(id=reply.get("id"),status=reply.get("status"),text="".join(messages),usage=use,
                    estimatedUSD=str(estimate(use)),preflightInput=count)


def authorized_transport(key):
    def send(url,data):
        if url not in (URL,URL+"/input_tokens"):
            raise ValueError("Unsupported destination")
        req=Request(url,data=json.dumps(data,ensure_ascii=False).encode("utf8"),
                    headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
        try:
            with urlopen(req,timeout=90) as result:
                return json.load(result)
        except HTTPError as error:
            raise ValueError(f"Responses API returned status {error.code}") from None
    return send


def plan():
    rows=[]
    for repeat in (1,2,3):
        for schema in (False,True):
            payload=request_for('Return one JSON object with an empty commands array.',structured=schema)
            rows.append(dict(id=f"minimal-{repeat}-{schema}",treatment="minimum",payload=payload))
    for size in SCALES:
        for repeat in (1,2):
            for warm in ((False,True) if repeat==1 else (True,False)):
                payload=request_for(task(LABELS[size],STEPS),contract=CONTRACT,cache=warm)
                rows.append(dict(id=f"n{size}-r{repeat}-cache{warm}",treatment="batched-work",
                                 size=size,cacheRequested=warm,payload=payload))
    return rows


def offline():
    events=[]
    fake={"id":"offline-only","status":"completed","output":[{"type":"message","content":[
              {"type":"output_text","text":"{\"commands\":[]}"}]}],
          "usage":{"input_tokens":1900,"input_tokens_details":{"cached_tokens":100,"cache_write_tokens":200},
                   "output_tokens":100,"output_tokens_details":{"reasoning_tokens":65}}}

    def transport(url,payload):
        events.append((url,payload))
        return {"input_tokens":1800} if url.endswith("/input_tokens") else fake

    no_cache=request_for("demo",CONTRACT)
    warm=request_for("demo",CONTRACT,cache=True)
    budget=RequestBudget(limit=1)
    receipt=budget.send(warm,transport)
    assert receipt["estimatedUSD"]=="0.00471" and receipt["usage"]["reasoning_output_tokens"]==65
    assert warm["input"][0]["content"][0]["prompt_cache_breakpoint"]=={"mode":"explicit"}
    assert "prompt_cache_breakpoint" not in no_cache["input"][0]["content"][0]
    assert warm["input"][1]==no_cache["input"][1] and not warm["store"] and not warm["tools"]
    try:
        budget.send(warm,transport)
    except ValueError:
        assert len(events)==2
    else:
        raise AssertionError("Exceeded permitted responses")
    def too_large(url,_):
        assert url.endswith("/input_tokens")
        return {"input_tokens":8001}
    try:
        RequestBudget().send(warm,too_large)
    except ValueError:
        pass
    else:
        raise AssertionError("Oversized response request was issued")
    return dict(mode="offline transport fixture",passed=True,responseRequestsSent=0,inputCountersSent=0,
                 checked=["stable prefix","explicit cache breakpoint","strict schema","no tools or storage",
                          "official counter projection","request cap","input cap","usage inclusion"],
                 plannedRequests=len(plan()),maxRequests=MAX_REQUESTS,plannedInferenceCeilingUSD=str(PLAN_MAX),
                 sampleMockUsage=receipt)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--planned-requests",action="store_true")
    p.add_argument("--live-id")
    p.add_argument("--approved",action="store_true")
    args=p.parse_args()
    if args.live_id:
        key=os.environ.get("OPENAI_API_KEY")
        if not args.approved or not key:
            p.error("Require separate project and cost approval and the existing project key in OPENAI_API_KEY.")
        matching=[row for row in plan() if row["id"]==args.live_id]
        if len(matching)!=1 or args.output.exists():
            p.error("Require one registered request ID and a fresh output path.")
        write(args.output,RequestBudget(1).send(matching[0]["payload"],authorized_transport(key)))
    elif args.planned_requests:
        write(args.output,plan())
    else:
        write(args.output,offline())
