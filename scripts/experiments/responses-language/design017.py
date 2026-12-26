"""Freeze shared 016 tasks, language instructions and both Responses requests."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cross-domain"))

import design016 as old
from design016 import ROOT, SCHEMA, proposal, read, sha, write
from responses015 import request_for

ROOT016 = ROOT / "artifacts/cross-domain016/frozen"
REFERENCE016 = ROOT / "docs/evidence/cross-domain016/preregister.json"
ROOT017 = ROOT / "artifacts/responses-language017"
REPORT = ROOT / "docs/evidence/responses-language017"
ARMS = ("cs", "air")
COMMON = """승인된 정책 식 편집
a와 b는 0 이상 signed i32이며 flag와 issued는 서로 독립인 bool입니다. Policy(a:i32,b:i32,flag:bool,issued:bool)->i32를 구현합니다. 산술은 연산 시점마다 signed i32 범위를 벗어나면 overflow입니다. 조건식은 선택된 분기만 평가합니다. 기존 동작과 발행 기록을 유지합니다.
commands 배열에 activate와 refine 순서로 각각 완전한 식 하나를 문자열 implementation에 넣습니다. activate의 forward는 ["flag","issued"]이며 refine의 forward는 []입니다. 모델은 호출자 범위와 파일, 권한을 지정하지 않습니다. 호스트가 결합합니다. 설명을 생략하고 요구된 JSON 객체만 반환합니다."""
SYNTAX = {
    "cs": "implementation은 한 줄 C# 식입니다. 십진 정수, true, false, a, b, flag, issued, +, - (이항 뺄셈 또는 음수 리터럴), *, ==, !=, <, <=, >, >=, !, &&, ||, 괄호, ?: 및 checked(...)를 사용할 수 있습니다. 산술은 기본 checked입니다. 문장, 메서드 선언, 호출, 외부 참조는 제외합니다. 문법 예시는 flag ? 7 : 8 입니다.",
    "air": "implementation은 AIR prefix 식입니다. 십진 정수, true, false, a, b, flag, issued, (add a b), (sub a b), (mul a b), (eq a b), (lt a b), (le a b), (if condition yes no)를 사용할 수 있습니다. 산술은 기본 checked입니다. 문장, 함수 선언, 호출, 외부 참조는 제외합니다. 문법 예시는 (if flag 7 8) 입니다.",
}


def source_lock():
    expected = read(REFERENCE016)["frozenSHA256"]
    old.verify_lock(ROOT016, expected)
    return expected


def request(row, arm):
    doc = request_for(proposal(row), COMMON, cache=True)
    doc["instructions"] = "Submit only the requested JSON for the approved policy expressions."
    doc["text"]["format"]["schema"] = SCHEMA
    doc["input"].insert(1, dict(role="developer", content=SYNTAX[arm]))
    return doc


def freeze(path):
    expected = source_lock()
    path.mkdir(parents=True)
    docket = []
    for row in read(ROOT016 / "schedule.json"):
        order = [dict(api="air", codex="cs")[name] for name in row["order"]]
        row = dict(row, order=order)
        docket.append(row)
        for arm in ARMS:
            write(path / "requests" / row["id"] / f"{arm}.json", request(row, arm))
    write(path / "schedule.json", docket)
    write(path / "inputs.json", dict(source016=expected,
        sharedContractUTF8=len(COMMON.encode()), schemaUTF8=len(json.dumps(SCHEMA, separators=(",", ":")).encode()),
        syntaxUTF8={arm: len(text.encode()) for arm, text in SYNTAX.items()}))
    write(path / "lock.json", {f.relative_to(path).as_posix(): sha(f)
                             for f in sorted(path.rglob("*")) if f.is_file()})
