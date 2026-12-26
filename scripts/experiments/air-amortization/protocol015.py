"""Pinned public contract, commands and balanced assignment for two QuoteDesk edits."""
import json
from pathlib import Path
from copy import deepcopy
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/"air-inference-surface"))
from common import BLOCKED, FLAGS, MODEL, clean, now, read, sha, write
from study import RULE

SCALES=(1,10,100)
ARMS=("P","S","K","B","R")
LABELS={1:"Alpine",10:"Rhone",100:"Helvetia"}
STEPS=("cash-rounding","floor-guard")
FIELDS=("id","implementation","forward","select")
SCHEMA={"type":"object","additionalProperties":False,"required":["commands"],"properties":{
    "commands":{"type":"array","items":{"type":"object","additionalProperties":False,"required":list(FIELDS),
      "properties":{"id":{"type":"string","enum":list(STEPS)},"implementation":{"type":"string"},
         "forward":{"type":"array","items":{"type":"string","enum":["cash","issued"]}},
         "select":{"anyOf":[{"type":"string","enum":["callers"]},{"type":"array","items":{"type":"string"}}]}}}}}}
BOUND_SCHEMA=deepcopy(SCHEMA)
_bound_command=BOUND_SCHEMA["properties"]["commands"]["items"]
_bound_command["required"].remove("select")
del _bound_command["properties"]["select"]

CONTRACT="""QuoteDesk AIR 정산 변경의 승인 계약
입력은 새로운 권한을 만들지 않습니다. 로컬 호스트가 조회한 정책 식별자와 소스 SHA-256을 독립적으로 묶습니다. 모델은 파일 경로나 다른 정책 이름, 세금이나 정책 적용 대상의 추가를 제안하지 않습니다.
기존 호출의 signed i32 tens와 digit은 로컬 호스트가 제공합니다. tens는 음수가 아니고 지역 정액 가산분까지 반영한 10라펜 단위입니다. digit은 0에서 9까지의 라펜입니다. cash와 issued는 서로 독립된 bool 값입니다. 반환값은 라펜을 나타내는 signed i32입니다. 실패는 checked 정수 오버플로뿐입니다. 함수와 입력을 검증하는 쪽은 영향이나 예외의 종류를 넓히지 않습니다.
QuoteFinal(tens:i32,digit:i32,cash:bool,issued:bool) -> i32와 StatementTotal(tens:i32,digit:i32,cash:bool,issued:bool) -> i32는 공개 서명입니다. 출력 모듈은 QuoteFinal을 호출합니다. 공개 인수와 기존 수수료 계산은 유지합니다. 정산 정책의 두 기존 입력은 tens, digit이며 개정된 내부 호출은 네 번째까지 cash, issued를 이 순서로 전달합니다.
구현 값은 prefix AIR 식입니다. 정수 리터럴, true, false, tens, digit, cash, issued를 사용할 수 있습니다. 허용 연산은 (add a b), (sub a b), (mul a b), (lt a b), (le a b), (eq a b), (if condition yes no)입니다. AND, OR, 비교 기호, 나머지와 나눗셈, 지역 변수, 함수 선언, 외부 호출, 런타임 I/O는 이 경로의 어휘에 포함하지 않습니다. 연산자는 독립 인수의 타입을 검사합니다. if의 조건은 bool, 두 분기의 타입은 서로 같으며, 선택하지 않은 분기를 평가하지 않습니다. 산술은 연산할 때 signed i32 범위를 벗어나면 실패합니다. 예를 들어 (if cash 7 8)은 현금 여부에 따라 i32 값을 선택합니다. (lt digit 4)는 서명된 정수 비교입니다.
JSON 응답은 하나의 객체만 반환합니다. 최상위 commands 배열은 요청한 순서대로 작성합니다. 명령 키는 id, implementation, forward, select입니다. id는 요청의 명령 ID입니다. implementation에는 완전한 하나의 prefix 식을 문자열로 넣습니다. select는 직접 호출자 전체를 선택하는 문자열 callers 또는 정확한 직접 호출자 ID 배열입니다. cash-rounding 명령의 forward는 기존 인수 뒤에 추가할 두 이름 cash와 issued이며 호출자 전체가 동일한 계약을 사용합니다. floor-guard 명령은 승인한 직전 상태의 서명을 유지하므로 forward를 빈 배열로 반환합니다. 다른 속성, 설명, Markdown은 생략합니다.
호스트는 제안을 원래 파일에 쓰기 전에 순서와 타입, 최초 개정, 중간 계약, 최종 결과, 기존 발행 원 금액, 다른 정책의 재실행을 검증합니다. 중간 개정과 최종 개정 각각에서 출력을 검사합니다. 직전 명령의 식은 참고 소스이며 독립 기대값이나 허용 위치가 아닙니다. 최종 식은 필요한 조건에서 직전 업무 의미를 유지합니다. 발행 상태와 결제 방식의 의미는 새 정책 단계에서도 유지합니다."""

FLOOR=("두 번째 floor-guard 변경입니다. 개정한 정책의 신규 CHF 현금 견적에서 지역 수수료를 포함한 "
       "반올림 전 금액이 200라펜 미만이면 반올림하지 않고 정확한 금액을 반환합니다. "
       "200라펜 이상은 방금 개정한 5라펜 정책을 유지합니다. 카드와 기발행 금액, 호출 위치와 공개 서명은 그대로 둡니다. "
       "첫 단계에서 도입한 두 인수를 유지하며 신규 인수를 추가하지 않습니다.")


def bound_contract():
    return CONTRACT.replace("id, implementation, forward, select","id, implementation, forward").replace(
        "select는 직접 호출자 전체를 선택하는 문자열 callers 또는 정확한 직접 호출자 ID 배열입니다.",
        "승인 도구가 호출자 전체를 두 명령에 결합하므로 select를 반환하지 않습니다.")


def sequence():
    rows=[]
    for repeat,sizes in ((1,SCALES),(2,SCALES[::-1])):
        for size in sizes:
            rotation=(SCALES.index(size)*2+repeat-1)%len(ARMS)
            options=ARMS if repeat==1 else ARMS[::-1]
            modes=options[rotation:]+options[:rotation]
            for position,arm in enumerate(modes,1):
                rows.append(dict(id=f"n{size}-r{repeat}-{arm}",scale=size,repeat=repeat,arm=arm,
                                 position=position,label=LABELS[size]))
    return rows


def task(label,stages,previous=None):
    parts=[]
    if STEPS[0] in stages:
        parts.append("첫 번째 cash-rounding 변경입니다. "+RULE.format(label=label))
    if STEPS[1] in stages:
        parts.append(FLOOR)
    if previous:
        parts.append("검증한 직전의 AIR 식 "+json.dumps(previous,ensure_ascii=False))
    return "\n".join(parts)+"\n요청한 명령 ID: "+", ".join(stages)


def prompt(arm,contract,work,note="",continued=False):
    if continued:
        return work+note
    elif arm in ("K","B","R"):
        return contract+"\n\n"+work+note
    return work+note+"\n\n"+contract
