"""Run the frozen, balanced QuoteDesk maintenance study against the signed-in Codex CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from corpus import CHANGED, HERE, REQUEST, ROOT, TARGET, read, render, sha, write
from runtime import BUILD, GUEST, ISOLATION, build_and_check, files, guards
import air_context
import air_edit
from air_policy import lower_expression, parse_json

sys.path.insert(0, str(HERE.parent/"library-economics"))
from run import BLOCKED, FLAGS, MODEL, infer

NATIVE_FUNCTION = re.compile(r"^    public static int (\w+)\(([^\n]*)\) => ([^\n]+);$", re.M)
PREFIX = "접두 표현은 (if predicate yes no), (lt a b), (le a b), (eq a b), (add a b), (sub a b), (mul a b), (함수id 인자...)입니다. 산술은 checked입니다."
ARM_HELP = {
    "cs": "C# 소스에서 rg로 계약을 찾고 지정 함수와 선택한 의존 함수를 읽습니다.",
    "air": "AIR JSON 소스에서 rg로 계약을 찾고 지정 함수와 선택한 의존 함수를 읽습니다.",
    "index": "AIR 인덱스에서 계약을 찾아 지정 함수와 선택한 의존 함수를 읽습니다.",
}
EDIT_FORMAT = {
    "cs": 'JSON {"edits":{"rate":"C# 식","shipping":"C# 식","coupon":"C# 식","vat_numerator":"C# 식"}}. '
          'C# 반환 식만 사용합니다. 조건 연산자와 기존 메서드 호출, checked 연산을 쓸 수 있습니다.',
    "air": 'JSON {"edits":{"rate":"접두 식","shipping":"접두 식","coupon":"접두 식","vat_numerator":"접두 식"}}. '
           '네 함수의 전체 반환 식을 제출합니다. '+PREFIX,
    "index": 'JSON {"vip":정수,"shippingCondition":"접두 식","couponCondition":"접두 식","couponThen":"접두 식","vatBody":"접두 식"}. '
             'vip는 rate의 VIP 분기 상수이며 배송 조건만 교체합니다. coupon=true 내부 기존 분기 앞에 쿠폰 조건과 참 결과를 삽입합니다. '
             'vatBody는 vat_numerator 전체 본문입니다. '+PREFIX,
}


def now():
    return datetime.now(UTC).isoformat()


def exact_object(value, keys):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError("Response fields do not match the requested format")
    return value


def model_json(path, prompt, measurements, max_bytes=12_000):
    if BLOCKED.is_set():
        raise ValueError("Account/model stop")
    answer, meta = infer(path, prompt)
    measurements.append(meta)
    if (meta["exit"] != 0 or not meta["threadId"] or meta["unexpectedTools"] or
            meta["messages"] != 1 or answer is None or len(answer.encode()) > max_bytes):
        raise ValueError("Inference did not produce one permitted answer")
    return parse_json(answer.strip().encode())


def discovery_prompt(mode, diagnostic, literal_find=False):
    selection = ' find에는 계약 ID "metro_partner"만 넣습니다.' if literal_find else ""
    return (REQUEST+"\n"+ARM_HELP[mode] +
            "\n첫 요청에서는 코드 답변을 제출하지 않습니다. 정확한 계약 검색어와 필요한 함수 ID 목록을 JSON으로 요청합니다. "
            "공개 대상 ID는 rate, shipping, coupon, vat_numerator입니다. 직접 및 전이 의존 함수도 조회할 수 있습니다. "
            'JSON 키는 find(문자열), read(함수 ID 배열), follow(불리언)입니다. JSON 객체만 반환합니다.'
            +selection+diagnostic)


def editing_prefix(mode, diagnostic):
    return (REQUEST+"\n공개 계약과 다른 함수는 유지합니다. 기존 계약에 속한 함수만 호출할 수 있습니다. "
            "응답은 마크다운 없는 JSON 객체 하나입니다. 원본에서 허용된 checked 산술과 지연 분기를 유지합니다.\n"
            +EDIT_FORMAT[mode]+diagnostic+"\n도구 응답\n")


def rg_path():
    winget = Path(os.environ["LOCALAPPDATA"])/"Microsoft/WinGet/Links/rg.exe"
    return str(winget) if winget.is_file() else shutil.which("rg")


def lookup(base, row, request):
    start = time.perf_counter()
    exact_object(request, ("find", "read", "follow"))
    names = request["read"]
    if (request["find"] != TARGET or type(names) is not list or not 1 <= len(names) <= 15 or
            not all(type(name) is str for name in names) or not set(CHANGED) <= set(names)
            or type(request["follow"]) is not bool):
        raise ValueError("Request must select the target and four intended methods")
    follow = request["follow"]
    zone = base/f"scale-{row['scale']}"
    fs = files(base, row["scale"], TARGET)
    dialect = row["mode"]
    measurement = dict(searchSeconds=0, indexBytes=0)
    if dialect == "index":
        index_path = zone/"index.json"
        index = air_context.read_index(index_path, frozen_hash(base, index_path))
        measurement["indexBytes"] = index_path.stat().st_size
        context, reads = air_context.query(zone/"air", index, TARGET, names, follow)
    else:
        folder = zone/("cs" if dialect == "cs" else "air")
        pattern = "*.cs" if dialect == "cs" else "*.air.json"
        cmd = [rg_path(), "-l", "-F", "-g", pattern, "--", TARGET, str(folder)]
        search_start = time.perf_counter()
        result = subprocess.run(cmd, capture_output=True, timeout=10, check=True)
        found = [Path(line).resolve() for line in result.stdout.decode("utf8").splitlines()]
        measurement.update(searchSeconds=time.perf_counter()-search_start, searchCommand=cmd,
                           searchStdoutBytes=len(result.stdout), filesEligible=len(list(folder.glob(pattern))))
        if found != [fs[dialect].resolve()]:
            raise ValueError("Search did not uniquely identify the target")
        source = fs[dialect].read_bytes()
        contract = fs["contract"].read_bytes()
        sig = parse_json(contract)
        if dialect == "cs":
            code = {match.group(1):match.group(3) for match in NATIVE_FUNCTION.finditer(source.decode())}
            id_by_name = {f["name"]:f["id"] for f in sig["functions"]}
            graph = {id_:sorted({id_by_name[word] for word in re.findall(r"\b(\w+)\(", code[fn]) if word in id_by_name})
                     for fn, id_ in id_by_name.items()}
            selected = air_context.closure(graph, names, follow)
            contract_by_id = {f["id"]:f for f in sig["functions"]}
            context = dict(profile=TARGET, roots=names, entries=[
                dict(signature=contract_by_id[name], body=code[contract_by_id[name]["name"]],
                     directDependencies=graph[name]) for name in selected])
        else:
            doc = parse_json(source)
            graph = {f["id"]:air_context.dependencies(f["body"]) for f in doc["functions"]}
            context = air_context.select(doc, sig, names, graph, follow)
        reads = dict(paths=[str(fs[dialect]), str(fs["contract"])],
                     sourceBytes=len(source), contractBytes=len(contract))
    # Identical dependent AIR context in the indexed and search arms.
    for entry in context["entries"]:
        if dialect != "cs":
            entry["body"] = render(entry["body"])
        signature = entry["signature"]
        entry["signature"] = {k:signature[k] for k in ("id","name","parameters","returns","effects","allowedFailures")}
    measurement.update(reads, totalSeconds=time.perf_counter()-start, closure=len(context["entries"]))
    return context, measurement


def frozen_hash(base, path):
    return read(base/"inputs.json")["locks"][path.resolve().relative_to(ROOT).as_posix()]


def edit_cs(source, contract, submitted):
    edits = exact_object(exact_object(submitted, ("edits",))["edits"], CHANGED)
    methods = {f["name"]:f for f in contract["functions"]}
    allowed_names = {f["name"] for f in contract["functions"] if f["id"] not in CHANGED}
    text = source.decode()
    changed = set()

    def replace(match):
        name, args = match.group(1, 2)
        method = methods[name]
        id_ = method["id"]
        if id_ not in edits:
            return match.group(0)
        expr = edits[id_]
        allow = allowed_names | {"checked", "true", "false"} | {p["id"] for p in method["parameters"]}
        if (type(expr) is not str or len(expr) > 1800 or not re.fullmatch(r"[a-zA-Z0-9_ ()+*<>=!?:,\-]+", expr)
                or any(name not in allow for name in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", expr))):
            raise ValueError("C# edit includes an unsupported token or call")
        changed.add(id_)
        return f"    public static int {name}({args}) => {expr};"

    result = NATIVE_FUNCTION.sub(replace, text)
    if changed != set(CHANGED):
        raise ValueError("C# changes exceed or omit their approved scope")
    return result


def edit_air(source, contract, submitted, mode):
    doc = parse_json(source)
    touched = {f["id"]:f for f in doc["functions"]}
    callable_ = {n:len(f["parameters"]) for n,f in touched.items() if n not in CHANGED}

    def lower(function, value, prefix):
        if type(value) is not str or len(value) > 1800:
            raise ValueError("AIR edit requires a bounded expression")
        body = lower_expression(value, {}, {p["id"] for p in touched[function]["parameters"]}, callable_)
        for _, node in air_edit.walk(body):
            node["id"] = prefix+node["id"]
        return body

    def function_edit(name, text):
        return dict(op="ReplaceFunction", function=name, body=lower(name, text, "edit_"))

    if mode == "air":
        edits = exact_object(exact_object(submitted, ("edits",))["edits"], CHANGED)
        ops = [function_edit(name, edits[name]) for name in CHANGED]
    else:
        body = exact_object(submitted, ("vip","shippingCondition","couponCondition","couponThen","vatBody"))
        shipping = touched["shipping"]["body"]
        ship_cond = lower("shipping", body["shippingCondition"], "ship_")
        ship_cond["id"] = shipping["condition"]["id"]
        ops = [
            dict(op="SetConstant", function="rate", node=touched["rate"]["body"]["then"]["id"], value=body["vip"]),
            dict(op="ReplaceCondition", function="shipping", node=shipping["id"], condition=ship_cond),
            dict(op="InsertBranch", function="coupon", node=touched["coupon"]["body"]["then"]["id"],
                 id="new_coupon_branch", condition=lower("coupon", body["couponCondition"], "coupon_test_"),
                 then=lower("coupon", body["couponThen"], "coupon_credit_")),
            function_edit("vat_numerator", body["vatBody"]),
        ]
    grants = [{k:op[k] for k in air_edit.scope(op)} for op in ops]
    auth = air_edit.authorize(source, contract, grants)
    edited, new_contract = air_edit.transform(source, contract, dict(operations=ops), auth)
    before, after = doc["functions"], edited["functions"]
    if (new_contract != contract or
            any(prior != new for prior, new in zip(before, after, strict=True) if prior["id"] not in CHANGED)):
        raise ValueError("AIR changes exceed the scope")
    return edited, ops, auth


def evaluate(base, row, literal_find):
    target = base/"trials"/row["id"]
    target.mkdir(parents=True)
    started = now()
    wall = time.perf_counter()
    attempts = []
    fs = files(base, row["scale"], TARGET)
    lang = "cs" if row["mode"] == "cs" else "air"
    for number in (1, 2):
        if BLOCKED.is_set():
            break
        run_dir = target/f"attempt-{number}"
        run_dir.mkdir()
        start = time.perf_counter()
        receipt = dict(number=number, inferences=[], status="failed", step="discovery")
        note = "\n앞선 시도는 "+attempts[-1]["step"]+" 단계의 공통 검증을 통과하지 못했습니다." if attempts else ""
        try:
            prompt = discovery_prompt(row["mode"], note, literal_find)
            receipt["commonRequirementBytes"] = len(REQUEST.encode())
            receipt["discoveryInstructionBytes"] = len(prompt.encode())-len(REQUEST.encode())
            request = model_json(run_dir/"discovery", prompt, receipt["inferences"])
            receipt["step"] = "retrieval"
            context, reads = lookup(base, row, request)
            write(run_dir/"tool-response.json", context)
            tool = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
            (run_dir/"tool-response.txt").write_text(tool, encoding="utf8", newline="\n")
            prefix = editing_prefix(row["mode"], note)
            receipt.update(retrieval=reads, toolResponseBytes=len(tool.encode()),
                           editingInstructionBytes=len(prefix.encode())-len(REQUEST.encode()))
            receipt["step"] = "editing"
            proposal = model_json(run_dir/"editing", prefix+tool, receipt["inferences"])
            receipt["step"] = "apply"
            source = fs[lang].read_bytes()
            contract = fs["contract"].read_bytes()
            for file in (fs[lang], fs["contract"]):
                if sha(file) != frozen_hash(base, file):
                    raise ValueError("Source or contract mutated")
            if lang == "cs":
                candidate = run_dir/"candidate.cs"
                candidate.write_text(edit_cs(source, parse_json(contract), proposal), encoding="utf8", newline="\n")
            else:
                candidate = run_dir/"candidate.air.json"
                doc, operations, approval = edit_air(source, contract, proposal, row["mode"])
                write(candidate, doc)
                write(run_dir/"operations.json", dict(operations=operations))
                write(run_dir/"approval.json", approval)
            receipt["step"] = "acceptance"
            report = build_and_check(lang, candidate, fs["contract"],
                                     read(base/f"scale-{row['scale']}"/"changed-oracle.json"), run_dir/"candidate.dll")
            write(run_dir/"changed-verification.json", report)
            receipt.update(changedMatched=report.get("isolation", {}).get("matched", 0),
                           compileSeconds=report["build"]["seconds"],
                           isolationSeconds=report.get("isolation", {}).get("call", {}).get("seconds", 0))
            if not report["ok"]:
                raise ValueError("The candidate failed build, isolation or the independent oracle")
            receipt["step"] = "regression"
            regressions = guards(base, row["scale"], lang)
            write(run_dir/"regressions.json", regressions)
            if not all(entry["ok"] for entry in regressions):
                raise ValueError("A non-target baseline rerun failed")
            receipt.update(regressionMatched=sum(r["matched"] for r in regressions),
                           regressionSeconds=sum(r["call"]["seconds"] for r in regressions),
                           status="passed", step="passed")
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
            receipt["message"] = str(error)[:250]
        receipt["seconds"] = time.perf_counter()-start
        attempts.append(receipt)
        write(run_dir/"receipt.json", receipt)
        if receipt["status"] == "passed":
            break
    result = dict(**row, startedAt=started, seconds=time.perf_counter()-wall, attempts=attempts,
                  status=attempts[-1]["status"] if attempts else "not-run")
    write(target/"trial.json", result)
    print(result["id"], result["status"], [(a["step"],a.get("message","")) for a in attempts], flush=True)
    return result


def run_study(base, workers, literal_find):
    manifest = read(base/"inputs.json")
    for name, expected in manifest["locks"].items():
        if sha(ROOT/name) != expected:
            raise ValueError(f"Frozen input changed: {name}")
    if (base/"trials").exists():
        raise ValueError("Use a fresh artifact directory for a new study")
    builders = [BUILD, ISOLATION, GUEST/"AIRSharp.SandboxRunner.dll",
                HERE/"runtime.py", HERE/"experiment.py", HERE.parent/"library-economics/run.py"]
    commands = [["codex","--version"], ["dotnet","--version"], [rg_path(),"--version"],
                ["wsl.exe","-d","Ubuntu","--exec","uname","-r"]]
    environment = [subprocess.check_output(cmd,text=True,timeout=20).strip() for cmd in commands]
    write(base/"protocol.json", dict(startedAt=now(), model=MODEL, flags=FLAGS, workers=workers,
        literalFind=literal_find,
        software=environment, revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        hashes={str(p.relative_to(ROOT)):sha(p) for p in builders}))
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda row:evaluate(base,row,literal_find),manifest["schedule"]))
    for name, expected in manifest["locks"].items():
        if sha(ROOT/name) != expected:
            raise ValueError(f"Post-study input hash changed: {name}")
    write(base/"ledger.json", dict(seconds=time.perf_counter()-start, accountStop=BLOCKED.is_set(), rows=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--literal-find", action="store_true",
                        help="Repeat all study arms with the exact contract ID specified in discovery.")
    args = parser.parse_args()
    run_study(args.base.resolve(), args.workers, args.literal_find)
