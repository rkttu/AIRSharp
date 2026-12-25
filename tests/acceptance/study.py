"""Run fresh paired inference on loopback and evaluate raw or revised candidates."""

import argparse
import collections
import hashlib
import json
import random
import socket
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

from acceptance import ENV, FROZEN, new_run
from corpus import ROOT, build, digest, json_bytes

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "protocol.json"
HARNESS = ROOT / "tests/AIRSharp.Experiment/bin/Release/net10.0/AIRSharp.Experiment.dll"
SYSTEM = "Implement the given pure, typed function from its contract. Return only the requested raw representation."
POLICY = (
    "The contract fixes name, ordered parameter IDs and types, return type, effects and allowed failures. "
    "Use signed i32 and bool only. No I/O, reflection, external calls, loops, other functions, or globals. "
    "Addition, subtraction and multiplication must be checked and can fail only when the contract permits overflow. "
    "A conditional evaluates only the selected branch. Return raw text without Markdown or explanations."
)
FORMATS = {
    "csharp": (
        "Return exactly one C# method declaration, no class or namespace. Use public static and int/bool, "
        "the exact contract names and order, and an expression body or a single return. Use checked(x + y) style "
        "for arithmetic, signed comparisons, and ?: for conditional logic. A declaration example for an unrelated "
        "function is: public static int Echo(int v) => v;"
    ),
    "air": (
        'Return one AIR JSON document: {"schemaVersion":"0.1","moduleId":"<contract moduleId>",'
        '"functions":[{"id":"<contract id>","name":"<contract name>","parameters":[{"id":"<parameter id>",'
        '"type":"i32 or bool"}],"returns":"i32 or bool","effects":[],"failures":[],"body":{...}}]}. '
        'Every expression has a unique lowercase "id" and "op". arg adds "parameter" with parameter ID. '
        'const adds "type" (i32 or bool) and a literal "value". add, sub, mul, eq, lt, le add "left" and '
        '"right" expressions. if adds "condition", "then" and "else" expressions. Set "failures":["overflow"] '
        'when using add, sub or mul. An expression example for an unrelated function is '
        '{"id":"n1","op":"arg","parameter":"v"}.'
    )
}


def compact(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prompt(arm, task, contract, vectors):
    return (f"{POLICY}\n{FORMATS[arm]}\nRequirement: {task['requirement']}\n"
            f"Contract: {compact(contract)}\nProvided examples: {compact(vectors)}")


def request(base, route, payload=None, timeout=180):
    request = urllib.request.Request(base + route,
                                     data=compact(payload).encode() if payload is not None else None,
                                     headers={"Content-Type": "application/json"})
    # Never send prompts through machine proxies.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def model_call(base, protocol, messages):
    start = time.monotonic()
    result = request(base, "/v1/chat/completions", dict(
        model="airsharp-study", messages=messages, temperature=protocol["temperature"],
        seed=protocol["inference_seed"], max_tokens=protocol["max_output_tokens_per_attempt"],
        cache_prompt=False, stream=False))
    prompt_tokens = result["usage"]["prompt_tokens"]
    completion_tokens = result["usage"]["completion_tokens"]
    choice = result["choices"][0]
    return dict(content=choice["message"]["content"], inputTokens=prompt_tokens,
                outputTokens=completion_tokens, finish=choice["finish_reason"],
                inferenceSeconds=round(time.monotonic()-start, 3),
                promptSha256=digest(compact(messages).encode()))


def assess(output, key, arm, raw, task, folder, manifest):
    path = output / "candidates" / (key + (".cs.txt" if arm == "csharp" else ".json.txt"))
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(raw.encode("utf-8"))
    start = time.monotonic()
    result = subprocess.run(["dotnet", HARNESS, arm, path,
                            folder / task["contract"], manifest["sha256"][task["contract"]],
                            folder / task["cases"], manifest["sha256"][task["cases"]],
                            output / (key + "-unpublished")], cwd=ROOT, env=ENV, capture_output=True,
                            encoding="utf-8", timeout=180)
    if result.returncode not in (0, 2, 3, 4, 5):
        raise RuntimeError(f"The controlled evaluator stopped: {result.returncode} {result.stderr}")
    verdict = json.loads(result.stdout)
    verdict["seconds"] = round(time.monotonic()-start, 3)
    verdict["candidateSha256"] = digest(raw.encode("utf-8"))
    if verdict.get("code") == "AIR5002":
        raise RuntimeError(f"The isolated evaluator was unavailable: {verdict}")
    return verdict


def controls(output, task, folder, manifest):
    candidate_name = "paired/sum.air.json"
    good_air = json.loads((folder / candidate_name).read_bytes())
    good_csharp = "public static int Sum(int x, int y) => checked(x + y);"
    mutations = [
        ("export_drift", lambda d: d["functions"][0].update(name="Other"), good_csharp.replace("Sum", "Other")),
        ("type_drift", lambda d: d["functions"][0]["parameters"][0].update(type="bool"),
         "public static int Sum(bool x, int y) => y;"),
        ("external_call", lambda d: d["functions"][0].update(body=dict(id="outside", op="call", function="abs", args=[])),
         "public static int Sum(int x, int y) => System.Math.Abs(x);"),
        ("unchecked_arithmetic", lambda d: d["functions"][0].update(failures=[]),
         "public static int Sum(int x, int y) => x + y;")
    ]
    results = []
    for key, mutate, csharp in mutations:
        copy = json.loads(compact(good_air))
        mutate(copy)
        for arm, raw in (("csharp", csharp), ("air", compact(copy))):
            verdict = assess(output, f"probe-{key}-{arm}", arm, raw, task, folder, manifest)
            results.append(dict(id=key, arm=arm, verdict=verdict, detected=verdict["status"] == "rejected" and verdict["phase"] == "policy"))
    return results


def summary(trials, probes):
    result = {}
    for arm in ("air", "csharp"):
        rows = [row for row in trials if row["arm"] == arm]
        calls = [attempt for row in rows for attempt in row["attempts"]]
        first = [row["attempts"][0]["verdict"] for row in rows]
        final = [row["attempts"][-1]["verdict"] for row in rows]
        final_failures = collections.Counter(v["code"] for v in final if v["status"] != "accepted")
        result[arm] = dict(tasks=len(rows), modelCalls=len(calls),
                           firstPass=sum(v["status"] == "accepted" for v in first),
                           finalPass=sum(v["status"] == "accepted" for v in final),
                           firstPolicyPass=sum(v["phase"] != "policy" for v in first),
                           revisions=len(calls)-len(rows),
                           policyDetected=sum(p["detected"] for p in probes if p["arm"] == arm),
                           policyProbes=sum(p["arm"] == arm for p in probes),
                           inputTokens=sum(c["inputTokens"] for c in calls),
                           outputTokens=sum(c["outputTokens"] for c in calls),
                           inferenceSeconds=round(sum(c["inferenceSeconds"] for c in calls), 3),
                           evaluatorSeconds=round(sum(c["verdict"]["seconds"] for c in calls), 3),
                           medianTrialTokens=statistics.median(sum(a["inputTokens"] + a["outputTokens"] for a in row["attempts"])
                                                                 for row in rows),
                           firstFailures=dict(collections.Counter(v["code"] for v in first if v["status"] != "accepted")),
                           finalFailures=dict(final_failures))
    return result


def experiment(args):
    output = new_run(args.output)
    protocol = json.loads(PROTOCOL.read_bytes())
    folder = output / "corpus"
    manifest = build(folder)
    if manifest != json.loads(FROZEN.read_bytes()):
        raise RuntimeError("Corpus differs from its preregistration.")
    if file_sha256(args.model) != protocol["model"]["sha256"]:
        raise RuntimeError("Unexpected local model SHA-256.")
    metadata = json.loads(args.runtime_lock.read_bytes())
    if file_sha256(args.server) != metadata["serverSha256"]:
        raise RuntimeError("Unexpected local inference server SHA-256.")

    for path in (args.model, args.server):
        if not path.resolve().is_relative_to(ROOT / ".tooling"):
            raise RuntimeError("Model and runtime must be project-local.")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    args_server = [args.server, "--model", args.model, "--host", "127.0.0.1", "--port", str(port),
                   "--ctx-size", str(protocol["context_tokens"]), "--threads", "4", "--parallel", "1",
                   "--n-gpu-layers", "0", "--alias", "airsharp-study"]
    with (output / "server.log").open("wb") as log:
        process = subprocess.Popen(args_server, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0)
        try:
            deadline = time.monotonic() + 90
            while True:
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Local inference server failed to become ready; see server.log.")
                try:
                    if request(base, "/health", timeout=3).get("status") == "ok":
                        break
                except (OSError, ValueError):
                    time.sleep(0.5)
            run_started = time.monotonic()
            rng = random.Random(protocol["schedule_seed"])
            schedule = manifest["studies"].copy()
            rng.shuffle(schedule)
            trials = []
            for task in schedule:
                arms = protocol["arms"].copy()
                rng.shuffle(arms)
                for arm in arms:
                    contract = json.loads((folder / task["contract"]).read_bytes())
                    vectors = json.loads((folder / task["cases"]).read_bytes())[:protocol["visible_vectors_per_task"]]
                    messages = [dict(role="system", content=SYSTEM),
                                dict(role="user", content=prompt(arm, task, contract, vectors))]
                    attempts = []
                    for attempt in range(protocol["max_revisions"]+1):
                        observed = model_call(base, protocol, messages)
                        key = f"{task['id']}-{arm}-{attempt+1}"
                        verdict = assess(output, key, arm, observed["content"], task, folder, manifest)
                        attempts.append(dict(observed, verdict=verdict))
                        if verdict["status"] == "accepted":
                            break
                        feedback = verdict.get("message", "One or more independent outputs differed from expectations.")
                        messages += [dict(role="assistant", content=observed["content"]),
                                     dict(role="user", content=f"First gate: {verdict['phase']} {verdict['code']}. "
                                                               f"{feedback} Return a corrected full raw candidate.")]
                    row = dict(id=task["id"], arm=arm, attempts=attempts)
                    trials.append(row)
                    with (output / "trials.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
                        stream.write(compact(row) + "\n")
                    print(f"{task['id']} {arm}: {attempts[-1]['verdict']['status']} in {len(attempts)} attempt(s)", flush=True)

            probes = controls(output, manifest["studies"][0], folder, manifest)
            artifact = dict(protocolSha256=digest(PROTOCOL.read_bytes()), corpusSha256=digest(FROZEN.read_bytes()),
                            runtime=metadata, model=protocol["model"], threads=4,
                            studySeconds=round(time.monotonic()-run_started, 3), summary=summary(trials, probes),
                            trials=trials, probes=probes)
            (output / "study-results.json").write_bytes(json_bytes(artifact))
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--runtime-lock", required=True, type=Path)
    experiment(parser.parse_args())
