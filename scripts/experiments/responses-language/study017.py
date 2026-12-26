"""Preregister and execute the same-model two-language Responses cohort."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from threading import BoundedSemaphore, Lock
import json
import os
import time

from design017 import ARMS, HERE, REPORT, ROOT017, ROOT016, ROOT, freeze, read, sha, source_lock, write
from direct_study015 import COUNT_ENDPOINT, MODEL_RATES, TransportError, transport_for
from protocol015 import MODEL, now
from responses015 import URL, estimate, normalized_usage
from gate017 import score

REFERENCE = REPORT / "preregister.json"
PAIRS, ATTEMPTS = 72, 2
MAX_REQUESTS = PAIRS * len(ARMS) * ATTEMPTS
MAX_INPUT, MAX_OUTPUT, COUNTER_RESERVE_INPUT = 2500, 1024, 4500
CEILING = D("15")
PREVIOUS_ESTIMATE, PREVIOUS_RESERVE = D("0.395968"), D("6.63168")
MILLION = D(1_000_000)
COUNTER_RESERVE = COUNTER_RESERVE_INPUT * D("2.50") / MILLION
GENERATION_RESERVE = (MAX_INPUT * D("2.50") + MAX_OUTPUT * D(10)) / MILLION


def docket(path):
    rows = read(path / "schedule.json")
    assert len(rows) == len({row["id"] for row in rows}) == PAIRS
    for arm in ARMS:
        assert sum(row["order"][0] == arm for row in rows) == PAIRS // 2
    assert PREVIOUS_RESERVE + MAX_REQUESTS * (COUNTER_RESERVE + GENERATION_RESERVE) <= CEILING
    for row in rows:
        for arm in ARMS:
            payload = read(path / "requests" / row["id"] / f"{arm}.json")
            assert len(json.dumps(payload, ensure_ascii=False).encode()) <= 4000
            assert (payload["model"], payload["reasoning"], payload["service_tier"], payload["max_output_tokens"],
                    payload["prompt_cache_options"], payload["tools"], payload["store"]) == (
                MODEL, {"effort": "low"}, "default", MAX_OUTPUT, {"mode": "explicit", "ttl": "30m"}, [], False)
    return rows


def register(path):
    docket(path)
    files = [HERE / name for name in ("design017.py", "gate017.py", "study017.py", "controls017.py",
             "Guard/Program.cs", "Guard/Guard.csproj")]
    files += [ROOT / "scripts/run-isolated.sh"]
    scripts = {str(p.relative_to(ROOT).as_posix()): sha(p) for p in files}
    return dict(inputLockSHA256=sha(path / "lock.json"), source016=source_lock(), codeSHA256=scripts,
                model=MODEL, pricesPerMillionUSD=MODEL_RATES, assignedPairs=PAIRS, attemptsPerArm=ATTEMPTS,
                responseCap=MAX_REQUESTS, counterCap=MAX_REQUESTS, inputCap=MAX_INPUT, outputCap=MAX_OUTPUT,
                counterReserveInput=COUNTER_RESERVE_INPUT, previousEstimateUSD=str(PREVIOUS_ESTIMATE),
                previousReserveUSD=str(PREVIOUS_RESERVE),
                totalWorstUSD=str(PREVIOUS_RESERVE + MAX_REQUESTS * (COUNTER_RESERVE + GENERATION_RESERVE)))


class Budget:
    def __init__(self, folder, transport):
        self.folder = folder
        self.transport = transport
        self.lock = Lock()
        self.capacity = BoundedSemaphore(5)
        self.counters = 0
        self.generated = 0
        self.halt = None
        self.seen = set()
        self.estimated = D(0)

    def event(self, route, identity):
        with self.lock:
            count = self.counters + (route == "counter")
            gen = self.generated + (route == "generation")
            reserve = PREVIOUS_RESERVE + count * COUNTER_RESERVE + gen * GENERATION_RESERVE
            if self.halt:
                raise TransportError("stopped-" + self.halt)
            if (count > MAX_REQUESTS or gen > MAX_REQUESTS or reserve > CEILING
                    or (route, identity) in self.seen or not 1 <= identity[-1] <= ATTEMPTS):
                self.halt = "budget-or-assignment"
                raise TransportError(self.halt)
            self.seen.add((route, identity))
            self.counters, self.generated = count, gen
            with (self.folder / "requests.jsonl").open("a", encoding="utf8", newline="\n") as journal:
                journal.write(json.dumps(dict(at=now(), route=route, id=identity[0], arm=identity[1],
                    attempt=identity[2], counters=count, generated=gen, cumulativeReserveUSD=str(reserve))) + "\n")
                journal.flush()
                os.fsync(journal.fileno())

    def stop(self, reason):
        with self.lock:
            if self.halt is None:
                self.halt = reason

    def proposal(self, frozen, row, arm, attempt):
        path = self.folder / "trials" / row["id"] / arm / f"attempt-{attempt}"
        if self.halt:
            return None
        path.mkdir(parents=True)
        identity = (row["id"], arm, attempt)
        payload = read(frozen / "requests" / row["id"] / f"{arm}.json")
        fields = ("model", "input", "instructions", "tools", "text", "reasoning")
        counter = {k: payload[k] for k in fields}
        receipt = dict(startedAt=now(), id=row["id"], arm=arm, attempt=attempt, sent=False)
        started = time.perf_counter()
        phase = "counter"
        answer = None
        with self.capacity:
            receipt["queueSeconds"] = time.perf_counter() - started
            active = time.perf_counter()
            try:
                self.event("counter", identity)
                before = time.perf_counter()
                count = self.transport(COUNT_ENDPOINT, counter)["input_tokens"]
                receipt.update(preflight=count, counterSeconds=time.perf_counter()-before)
                if type(count) is not int or not 0 < count <= MAX_INPUT:
                    self.stop("input-cap")
                    raise TransportError("input-cap")
                phase = "generation"
                self.event("generation", identity)
                receipt["sent"] = True
                before = time.perf_counter()
                response = self.transport(URL, payload)
                receipt["generationSeconds"] = time.perf_counter()-before
                usage = normalized_usage(response)
                estimated = estimate(usage)
                with self.lock:
                    self.estimated += estimated
                receipt.update(usage=usage, estimateUSD=str(estimated), status=response.get("status"),
                    responseId=response.get("id"), model=response.get("model"), tier=response.get("service_tier"),
                    reason=(response.get("incomplete_details") or {}).get("reason"))
                if (usage["input_tokens"] > MAX_INPUT or usage["output_tokens"] > MAX_OUTPUT
                        or receipt["tier"] != "default" or receipt["model"] != MODEL):
                    self.stop("observed-cap-or-model")
                    raise TransportError("observed-cap-or-model")
                pieces = [part["text"] for m in response["output"] if m["type"] == "message"
                          for part in m["content"] if part["type"] == "output_text"]
                visible = "".join(pieces)
                (path / "response.txt").write_text(visible, encoding="utf8", newline="\n")
                if receipt["status"] == "completed":
                    answer = visible
            except TransportError as error:
                receipt.update(error=error.status, phase=phase, providerCode=error.code, providerParam=error.param)
                if error.status in (400, 401, 403, 404, 429):
                    self.stop("http-" + str(error.status))
            except (KeyError, ValueError, TypeError):
                self.stop("invalid-provider-receipt")
                receipt.update(error="invalid-provider-receipt", phase=phase)
            receipt["seconds"] = time.perf_counter() - active
        write(path / "api.json", receipt)
        return dict(answer=answer, receipt=receipt, path=path)


def execute(root, key):
    frozen = root / "frozen"
    pinned = read(REFERENCE)
    if register(frozen) != pinned:
        raise ValueError("The planned gate, source or request manifest changed")
    for file, digest in read(frozen / "lock.json").items():
        if sha(frozen / file) != digest:
            raise ValueError("Planned input changed: " + file)
    controls = read(root / "offline/controls.json")
    if not controls["ok"] or controls["registeredSHA256"] != sha(REFERENCE):
        raise ValueError("The frozen live harness has no passing offline control")
    live = root / "live"
    live.mkdir()
    write(live / "protocol.json", dict(pinned, startedAt=now(), controlsSHA256=sha(root / "offline/controls.json")))
    meter = Budget(live, transport_for(key))
    begin = time.perf_counter()
    plan = docket(frozen)

    def evaluate(row, arm, proposal, builder):
        path, text = proposal["path"], proposal["answer"]
        if text is None:
            proof = dict(ok=False, reason="provider", stages=[], seconds=0)
            write(path / "adjudication.json", proof)
        else:
            proof = score(row, arm, text, path, builder)
        return dict(api=proposal["receipt"], verdict=proof, path=path.relative_to(live).as_posix())

    def pair(row, builder):
        first = {arm: meter.proposal(frozen, row, arm, 1) for arm in row["order"]}
        attempts = {arm: [] for arm in ARMS}
        for arm in row["order"]:
            if first[arm] is None:
                continue
            verdict = evaluate(row, arm, first[arm], builder)
            attempts[arm].append(verdict)
            if not verdict["verdict"]["ok"] and verdict["verdict"]["reason"] != "isolation":
                retry = meter.proposal(frozen, row, arm, 2)
                if retry is not None:
                    attempts[arm].append(evaluate(row, arm, retry, builder))
        result = dict(row=row, arms=attempts)
        write(live / "pairs" / (row["id"] + ".json"), result)
        print(row["id"], [(a,len(v),v[-1]["verdict"].get("reason","ok") if v else "not-started")
                          for a,v in attempts.items()], flush=True)
        return result

    with ThreadPoolExecutor(max_workers=6) as builder, ThreadPoolExecutor(max_workers=10) as workers:
        paired = list(workers.map(lambda row: pair(row, builder), plan))
    source_lock()
    write(live / "ledger.json", dict(pairs=paired, seconds=time.perf_counter()-begin, halt=meter.halt,
         counters=meter.counters, generated=meter.generated, estimateUSD=str(meter.estimated),
         cumulativeEstimateUSD=str(PREVIOUS_ESTIMATE+meter.estimated), cumulativeReserveUSD=str(
             PREVIOUS_RESERVE+meter.counters*COUNTER_RESERVE+meter.generated*GENERATION_RESERVE)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run"))
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    key = os.environ.pop("OPENAI_API_KEY", "")
    if args.action == "freeze":
        freeze(ROOT017 / "frozen")
        with REFERENCE.open("x", encoding="utf8", newline="\n") as handle:
            json.dump(register(ROOT017 / "frozen"), handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    elif args.approved and key:
        execute(ROOT017, key)
    else:
        raise SystemExit("Live generation requires approval and the API key in this process")


if __name__ == "__main__":
    main()
