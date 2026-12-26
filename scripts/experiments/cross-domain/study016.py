"""Run the preregistered, paired, existing-login Codex and direct API cohort."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Event, Lock
import time

from design016 import DOMAINS, ROOT, SCHEMA, freeze, read, sha, verify_lock, write
from protocol015 import BLOCKED, MODEL, now
from client015 import evidence, invoke
from direct_study015 import Meter, RESERVED_RESPONSE, RESERVED_COUNTER, MODEL_RATES, transport_for
from gate016 import adjudicate, baseline

REFERENCE = ROOT / "docs/evidence/cross-domain016/preregister.json"
ARTIFACT = ROOT / "artifacts/cross-domain016"
PAIRS = 72
ATTEMPTS = 2
PRIOR_ESTIMATE = Decimal("0.139438")
PRIOR_RESERVE = Decimal("2.56224")


def registered(frozen):
    rows = read(frozen / "schedule.json")
    assert len(rows) == len({r["id"] for r in rows}) == PAIRS
    counts = [sum(r["domain"] == domain and r["repeat"] == repeat for r in rows)
              for domain in DOMAINS for repeat in (1, 2)]
    assert counts == [12] * 6
    reserve = PAIRS * ATTEMPTS * (RESERVED_RESPONSE + RESERVED_COUNTER)
    assert reserve + PRIOR_RESERVE <= Decimal("15")
    return dict(frozenSHA256=sha(frozen / "lock.json"),
                scriptSHA256={p.name: sha(p) for p in sorted(Path(__file__).parent.glob("*.py"))
                              if p.name != "measure016.py"},
                model=MODEL, reasoning="low", pairs=PAIRS, attemptsPerArm=ATTEMPTS, requestCap=PAIRS * ATTEMPTS,
                counterCap=PAIRS * ATTEMPTS, priorEstimateUSD=str(PRIOR_ESTIMATE),
                priorReserveUSD=str(PRIOR_RESERVE), rateUSDPerMillion=MODEL_RATES,
                newReserveUSD=str(reserve), cumulativeReserveUSD=str(reserve + PRIOR_RESERVE))


def run(root, key):
    frozen = root / "frozen"
    preregistered = read(REFERENCE)
    if registered(frozen) != preregistered:
        raise ValueError("The source or protocol differs from the preregistered manifest")
    verify_lock(frozen, preregistered["frozenSHA256"])
    trial = root / "live"
    trial.mkdir()  # An existing live journal, including an incomplete run, prevents a new spend.
    write(trial / "protocol.json", dict(preregistered, startedAt=now()))
    api_stop = Event()
    capacity = BoundedSemaphore(3)
    transport = transport_for(key)
    branches = {}
    for domain in DOMAINS:
        for repeat in (1, 2):
            folder = trial / "api" / domain / f"r{repeat}"
            folder.mkdir(parents=True)
            branches[(domain, repeat)] = (Meter(folder, transport), Lock())

    def predict(row, arm, attempt):
        request = frozen / "requests" / row["id"]
        if arm == "api":
            journal, guard = branches[(row["domain"], row["repeat"])]
            queue_at = time.perf_counter()
            with guard, capacity:
                queued = time.perf_counter() - queue_at
                if api_stop.is_set():
                    return None
                t = journal.root / "trials" / row["id"] / f"attempt-{attempt}"
                sent = journal.send(dict(id=row["id"], treatment="batched-work",
                                         payload=read(request / "responses.json")), attempt)
                if journal.halt:
                    api_stop.set()
                output = (t / "response.txt").read_text(encoding="utf8") if (
                    sent.get("status") == "completed" and not sent.get("error")) else None
        else:
            if BLOCKED.is_set():
                return None
            queued = 0
            t = trial / "codex" / row["id"] / f"attempt-{attempt}"
            with TemporaryDirectory(prefix="air-016-codex-") as workspace:
                raw, sent = invoke(t, Path(workspace), (request / "codex.txt").read_text(encoding="utf8"),
                                   True, schema=SCHEMA)
            output = raw if evidence(sent) else None
        return t, output, sent, queued

    def validate(row, result, builder):
        target, text, inference, waiting = result
        if text is None:
            validation = dict(ok=False, stages=[], reason="provider-or-evidence", seconds=0)
            write(target / "adjudication.json", validation)
        else:
            validation = adjudicate(frozen, row, text, target, builder)
        return dict(inference=inference, validation=validation, transportQueueSeconds=waiting,
                    path=target.relative_to(trial).as_posix())

    def pair(row, builder):
        arms = {arm: [] for arm in row["order"]}
        initial = {arm: predict(row, arm, 1) for arm in row["order"]}
        for arm in row["order"]:
            if initial[arm] is None:
                continue
            first = validate(row, initial[arm], builder)
            arms[arm].append(first)
            if not first["validation"]["ok"]:
                second = predict(row, arm, 2)
                if second is not None:
                    arms[arm].append(validate(row, second, builder))
        proof = dict(row=row, arms=arms)
        write(trial / "pairs" / (row["id"] + ".json"), proof)
        print("pair", row["id"], [(arm, len(attempts),
              bool(attempts and attempts[-1]["validation"]["ok"])) for arm, attempts in arms.items()], flush=True)
        return proof

    started = time.perf_counter()
    rows = read(frozen / "schedule.json")
    with ThreadPoolExecutor(max_workers=6) as build_pool:
        original = baseline(frozen, root / "baseline", build_pool)
        if not all(p["ok"] for p in original):
            raise ValueError("Isolated baseline failed before live requests")
        with ThreadPoolExecutor(max_workers=10) as pairs:
            proof = list(pairs.map(lambda r: pair(r, build_pool), rows))
    journal = [dict(domain=k[0], repeat=k[1], counters=m.count, generated=m.generated, halt=m.halt,
                   observedEstimateUSD=str(m.estimated)) for k, (m, _) in branches.items()]
    assert sum(p["counters"] for p in journal) <= PAIRS * ATTEMPTS
    assert sum(p["generated"] for p in journal) <= PAIRS * ATTEMPTS
    verify_lock(frozen, preregistered["frozenSHA256"])
    write(trial / "ledger.json", dict(pairs=proof, journal=journal, seconds=time.perf_counter() - started,
                                    baseline=original, accountHalt=BLOCKED.is_set(), apiHalt=api_stop.is_set()))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("freeze", "run", "verify"))
    cli.add_argument("--approved", action="store_true")
    args = cli.parse_args()
    key = os.environ.pop("OPENAI_API_KEY", "")
    if args.mode == "freeze":
        freeze(ARTIFACT / "frozen")
        with REFERENCE.open("x", encoding="utf8", newline="\n") as target:
            import json
            json.dump(registered(ARTIFACT / "frozen"), target, ensure_ascii=False, indent=2)
            target.write("\n")
    elif args.mode == "verify":
        verify_lock(ARTIFACT / "frozen", read(REFERENCE)["frozenSHA256"])
    elif args.approved and key:
        run(ARTIFACT, key)
    else:
        raise SystemExit("Live run requires explicit approval and a process-scoped API key")


if __name__ == "__main__":
    main()
