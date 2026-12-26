"""Frozen public prompts and independent pre-inference fixture preparation."""
from copy import deepcopy
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent / "air-amortization"),
                str(HERE.parent / "maintenance-scale"), str(ROOT / "scripts")]

from protocol015 import BOUND_SCHEMA, read, sha, write
from responses015 import request_for
from corpus import signature
from air_policy import lower_expression
from oracle016 import DOMAINS, SIZES, cases

ARGS = ("a", "b", "flag", "issued")
STEPS = ("activate", "refine")
SHARD = 24
CONTRACT = """AIR 승인 편집 계약
정수 a, b는 0 이상인 signed i32이고 flag와 issued는 서로 독립인 bool입니다. 반환값은 i32입니다. issued가 참이면 이미 발행한 기록입니다. 기존 동작을 우회하거나 평가 순서 때문에 새 overflow가 발생하면 인수에 실패합니다.
정책 함수의 공개 서명은 Policy(a:i32,b:i32,flag:bool,issued:bool)->i32입니다. implementation에는 전체 정책을 나타내는 prefix 식 하나를 넣습니다. 정수 리터럴, true, false, a, b, flag, issued와 (add a b), (sub a b), (mul a b), (lt a b), (le a b), (eq a b), (if condition yes no)만 허용합니다. 예를 들어 (if flag 7 8)은 bool에 따라 정수를 선택합니다. if의 두 분기는 같은 타입이며 선택하지 않은 분기는 평가하지 않습니다. 산술 중 signed i32 범위를 벗어나면 overflow입니다. 지역 변수, and/or 및 외부 함수 호출은 없습니다. 기존 규칙도 식에 포함합니다.
모델은 변경 위치, 파일, 권한을 선택하지 않습니다. 호스트가 변경을 승인한 전체 호출자 및 원본 해시를 해당 명령에 결합합니다. 두 명령을 activate 다음 refine 순서로 배치합니다. 두 명령의 implementation은 각각의 시점에서 실행 가능한 완전한 독립 식이며 두 번째 명령의 구현은 수정한 업무 조건과 그대로 유지되는 기존 동작을 모두 포함합니다. activate의 forward는 기존 두 인수 뒤에 순서대로 ["flag","issued"]를 붙입니다. refine의 forward는 []입니다. 응답은 도구 실행 없이 commands 배열이 있는 JSON 객체 하나를 반환합니다. 각 명령에는 id, implementation, forward만 포함합니다."""

BASE = {
    "inventory": "(if (lt a b) 0 (sub a b))",
    "approval": "(if issued b (if (eq b 1) (if (le a 10000) 2 4) b))",
    "sla": "(add a 60)",
}
PUBLIC = {
    "inventory": "재고 관리. a는 현재고, b는 예약 수량입니다. 기존 가용량은 현재고에서 예약 수량을 뺀 값과 0 중 큰 값입니다.",
    "approval": "승인 워크플로. a는 금액, b는 상태입니다. 0 초안, 1 대기, 2 승인, 3 반려, 4 상신입니다. 기존 대기 상태는 금액 10000 이하일 때 승인, 위일 때 상신합니다. 그 밖의 상태와 모든 발행 기록은 원래 상태를 반환합니다.",
    "sla": "SLA 산정. a는 접수 시각(분), b는 일시정지 시간(분)입니다. 기존 기한은 접수 시각에 60분을 더한 값입니다.",
}
RULES = {
    "inventory": (
        ("기존 가용량에서 안전재고 3개를 빼고 결과가 음수면 0을 반환합니다.",
         "안전재고 공제는 현재고 20개 이상에만 적용합니다. 나머지는 기존 가용량을 냅니다."),
        ("예약 2개를 풀어 조정 예약 수량을 0 이상으로 제한한 후 조정 가용량을 계산합니다.",
         "예약 수량이 5개 이상인 경우에만 해제합니다. 그 밖의 경우 기존 가용량을 냅니다."),
        ("가용량 중 최대 7개만 제공합니다.",
         "현재고 25개 이상이면 상한을 11개로 높입니다. 그 밖의 7개 상한은 유지합니다."),
        ("가용량이 최소 출고 수량 4개에 못 미치면 0을 반환합니다. 이상이면 가용량 전부를 반환합니다.",
         "예약이 12개 이상이면 최소 출고 수량을 6개로 높입니다. 그 밖의 4개 기준은 유지합니다.")),
    "approval": (
        ("대기 건의 승인 한도를 12000으로 높입니다.",
         "대기 건 승인 한도를 14000으로 높입니다."),
        ("초안 상태는 접수하여 대기로 전환합니다.",
         "금액이 500 이상인 초안만 대기로 전환합니다. 나머지 초안은 유지합니다."),
        ("반려 건 중 금액이 2000 이하인 건을 대기로 되돌립니다.",
         "금액 1000 이하는 초안으로 되돌리고 1001 이상 2000 이하는 대기로 되돌립니다. 2000 초과는 유지합니다."),
        ("기존에 상신된 건 중 금액이 2500 이하인 건을 승인합니다.",
         "2500 이하 승인은 유지하고 기존 상신 건 중 금액 5000 이상은 반려합니다. 중간 금액의 상신은 유지합니다.")),
    "sla": (
        ("기존 기한을 계산한 뒤 일시정지 시간 전부를 더해 연장합니다.",
         "기존 기한 뒤에 더할 일시정지 시간 보상을 최대 30분으로 제한합니다."),
        ("신속 처리 기한은 접수 시각부터 40분으로 계산합니다.",
         "일시정지 10분 이상이면 신속 처리 기한을 접수 시각부터 50분으로 계산합니다. 10분 미만의 40분 기준은 유지합니다."),
        ("일시정지 15분 이상이면 기존 기한을 계산한 뒤 20분 더합니다. 나머지 기한은 기존과 같습니다.",
         "일시정지 40분 이상이면 기존 기한에 30분, 15분 이상 40분 미만이면 20분만 더합니다. 15분 미만은 유지합니다."),
        ("일시정지 시간 최대 20분을 60분에서 먼저 차감해 남은 처리 시간을 구한 후 접수 시각에 더합니다.",
         "일시정지가 5분 이하이면 차감하지 않습니다. 5분을 초과하면 첫 변경의 차감 방식을 유지합니다.")),
}
SCHEMA = deepcopy(BOUND_SCHEMA)
COMMAND = SCHEMA["properties"]["commands"]["items"]["properties"]
COMMAND["id"]["enum"] = list(STEPS)
COMMAND["forward"]["items"]["enum"] = ["flag", "issued"]


def schedule():
    for repeat in (1, 2):
        for task in (range(1, 5) if repeat == 1 else range(4, 0, -1)):
            for index, size in enumerate(SIZES if repeat == 1 else SIZES[::-1]):
                start = (task + index + repeat) % len(DOMAINS)
                for domain in DOMAINS[start:] + DOMAINS[:start]:
                    slot = (DOMAINS.index(domain) + task + SIZES.index(size) + repeat) % 2
                    yield dict(id=f"{domain}-{task}-n{size}-r{repeat}", domain=domain, task=task, size=size,
                               repeat=repeat, order=("api", "codex") if slot else ("codex", "api"))


def proposal(row):
    domain, task, size = (row[k] for k in ("domain", "task", "size"))
    first, second = RULES[domain][task - 1]
    return (f"{PUBLIC[domain]} 승인한 소비자 {size}개 모두에 두 변경을 적용합니다. "
            "flag가 참인 신규 기록에만 개정 규칙을 적용합니다. 그 밖의 기록에는 기존 정책을 적용합니다. "
            "각 변경에서 설명하지 않은 기존 동작을 유지합니다.\n"
            f"activate. {first}\nrefine. {second}")


def payload(row):
    body = request_for(proposal(row), CONTRACT, cache=row["repeat"] == 2)
    body["text"]["format"]["schema"] = SCHEMA
    return body


def argument(name):
    return dict(id="arg_" + name, op="arg", parameter=name)


def invoke_node(name, *args):
    return dict(id="root", op="call", function=name, args=list(args))


def lower(expr, parameters=ARGS):
    return lower_expression(expr, {}, set(parameters), {})


def function(key, name, expr, parameters=ARGS):
    return dict(id=key, name=name, parameters=[dict(id=p, type="bool" if p in ARGS[2:] else "i32")
                for p in parameters], returns="i32", effects=[], failures=["overflow"], body=expr)


def fixture(domain, indexes, shard):
    legacy = ("a", "b", "issued")
    items = [function("legacy", "Legacy", lower(BASE[domain], legacy), legacy),
             function("policy", "Policy", invoke_node("legacy", *(argument(p) for p in legacy))),
             function("unchanged", "Unchanged", invoke_node("legacy", *(argument(p) for p in legacy)))]
    for index in indexes:
        args = [argument(p) for p in legacy]
        dimension = 0 if domain == "approval" else 1
        if index % 3:
            args[dimension] = lower(f"(add {legacy[dimension]} {index % 3})", legacy)
        items.extend((function(f"reader{index:03}", f"Reader{index:03}", invoke_node("legacy", *args)),
                      function(f"projection{index:03}", f"Projection{index:03}",
                               invoke_node(f"reader{index:03}", *(argument(p) for p in ARGS)))))
    return dict(schemaVersion="0.1", moduleId=f"{domain}_suite_{shard:02}", functions=items)


def freeze(out):
    out.mkdir(parents=True)
    source = out / "source"
    oracle = out / "hidden"
    for domain in DOMAINS:
        for size in SIZES:
            for shard, start in enumerate(range(0, size, SHARD)):
                indexes = list(range(start, min(start + SHARD, size)))
                path = Path(domain) / f"n{size}" / f"s{shard}"
                program = fixture(domain, indexes, shard)
                write(source / path / "initial.air.json", program)
                write(source / path / "contract.json", signature(program))
                write(source / path / "scope.json", [f"reader{i:03}" for i in indexes])
                for task in range(1, 5):
                    for stage in (0, 1, 2):
                        write(oracle / path / f"t{task}-stage{stage}.json",
                              cases(domain, task, stage, indexes, shard == 0))
    write(out / "schedule.json", list(schedule()))
    write(out / "schema.json", SCHEMA)
    for row in schedule():
        target = out / "requests" / row["id"]
        write(target / "responses.json", payload(row))
        (target / "codex.txt").write_text(CONTRACT + "\n\n" + proposal(row), encoding="utf8", newline="\n")
    write(out / "lock.json", {p.relative_to(out).as_posix(): sha(p)
                             for p in sorted(out.rglob("*")) if p.is_file()})


def verify_lock(out, expected):
    if sha(out / "lock.json") != expected:
        raise ValueError("The frozen lock differs from the registered SHA-256")
    for name, stamp in read(out / "lock.json").items():
        if sha(out / name) != stamp:
            raise ValueError(f"Frozen input changed: {name}")
