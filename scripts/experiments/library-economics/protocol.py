"""Predeclared workload, independent oracle, and deterministic AIR fixture composition."""
from dataclasses import dataclass
import hashlib
import itertools
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
ARMS = "ABCDE"
TASK_ORDER = ("order", "service", "order", "service", "order")
MODEL = "gpt-6.2-sol"
FLAGS = [
    "exec", "--model", MODEL, "-c", 'forced_login_method="chatgpt"', "-c", 'model_provider="openai"',
    "-c", 'model_reasoning_effort="low"', "-c", 'web_search="disabled"', "-c", "hide_agent_reasoning=true",
    "-c", "project_doc_max_bytes=0", "--disable", "memories", "--disable", "shell_tool",
    "--disable", "plugins", "--disable", "multi_agent_v2", "--ephemeral", "--sandbox", "read-only",
    "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--color", "never", "--json",
]
LIBRARY = """승인 라이브러리의 Credit 함수는 amount와 member를 받아 아래 회원 적립금 규칙을 그대로 수행합니다.
순수 함수이며 파라미터 순서와 시그니처는 Credit(amount:i32, member:bool) -> i32입니다."""
RULE = """입력 순서와 이름은 amount(부호 있는 i32 정수), member(bool), coupon(bool)입니다. i32 결과를 반환합니다.
모든 덧셈 및 뺄셈은 checked입니다. 부수 효과는 없습니다.
amount가 0 이하이면 즉시 0을 반환합니다. amount가 2000000000을 넘으면 보험 보증금 500000000을 원금에 checked로 합산해 즉시 반환합니다.
다른 금액에서는 회원 적립금으로 원금을 먼저 줄입니다. 회원이고 amount가 100000 이상이면 12000, 회원이고 amount가 60000 이상 100000 미만이면 6000, 그 외에는 0입니다."""
TASKS = {
    "order": ("쿠폰이 있고 회원 적립금 차감 후 금액이 70000 이상이면 3000원을 차감합니다. 이후 55000원 미만이면 배송비 2500원을 더합니다. 마지막 금액을 반환합니다.",
              "쿠폰 기준 70000을 72000으로, 무료 배송 기준 55000을 57000으로 올립니다. 다른 규칙을 유지합니다."),
    "service": ("쿠폰이 있고 회원 적립금 차감 후 금액이 40000 이상이면 1800원을 차감합니다. 이후 30000원 이하이면 방문비 1100원을 더합니다. 마지막 금액을 반환합니다.",
                "쿠폰 기준 40000을 42000으로, 방문비 기준 30000을 32000으로 올립니다. 다른 규칙을 유지합니다."),
}
JSON_FORMAT = """응답은 완전한 JSON 객체 하나입니다. AIR 0.1 moduleId는 economy_study이고, functions에는 evaluate 하나만 넣습니다.
함수에는 id=evaluate, name=Evaluate, parameters=[{id:amount,type:i32},{id:member,type:bool},{id:coupon,type:bool}], returns=i32, effects=[], failures=[overflow], body가 들어갑니다. 모든 키 및 문자열 값은 JSON 큰따옴표로 감쌉니다. 각 노드 id는 함수 안에서 고유한 소문자 식별자입니다.
지원하는 노드 형태:
{id,op:"arg",parameter}; {id,op:"const",type:"i32"|"bool",value}
{id,op:"add"|"sub"|"mul"|"eq"|"lt"|"le",left:node,right:node}
{id,op:"if",condition:node,then:node,else:node}"""
FORMAT = {
    "A": "고정 AIRSharp.Generated.AirExports 클래스에 삽입할 C# static 메서드만 적습니다. 공개 시그니처는 public static int Evaluate(int amount, bool member, bool coupon)입니다. 패키지 없이 규칙을 구현합니다.",
    "B": "고정 AIRSharp.Generated.AirExports 클래스에 삽입할 C# static 메서드만 적습니다. 공개 시그니처는 public static int Evaluate(int amount, bool member, bool coupon)입니다. 이미 고정된 Company.Study.Credits 1.0.0의 Study.Shared.Credits.Credit(amount, member)를 실제로 호출합니다. 패키지 코드를 붙여 넣지 않습니다.",
    "C": JSON_FORMAT,
    "D": JSON_FORMAT + '\n{id,op:"call",function:"credit",args:[node,node]}로 승인 함수 credit을 실제 호출합니다. 링커가 라이브러리를 붙이므로 출력의 functions에 credit을 적지 않습니다.',
    "E": """응답은 공백으로 구분하는 접두 S-expression 하나입니다. 이 형식의 입력 참조는 amount, member, coupon이고 리터럴은 signed i32 정수, true, false입니다.
지원 문법은 (add a b), (sub a b), (mul a b), (eq a b), (lt a b), (le a b), (if condition whenTrue whenFalse), (credit amount member)입니다.
(credit a b)로 승인 라이브러리 함수를 실제 호출합니다. 바인딩, 별칭, 사용하지 않는 문법, 겉을 감싸는 선언은 없습니다. 변환기가 Evaluate 시그니처를 추가합니다.""",
}


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def schedule():
    return [dict(id=f"{idx+1:02}-{arm}", block=idx+1, position=slot+1, arm=arm, task=task)
            for idx, task in enumerate(TASK_ORDER)
            for slot, arm in enumerate(ARMS[idx:] + ARMS[:idx])]


def prompt(arm, task, stage, previous=None, feedback=None):
    reuse = ("\n" + LIBRARY) if arm in "BDE" else ""
    request = RULE + "\n" + TASKS[task][0]
    if stage == "edit":
        request += "\n후속 변경 요구\n" + TASKS[task][1] + "\n수정 대상으로 승인된 이전 응답\n" + previous
    if feedback:
        request += "\n직전 시도의 실패 분류\n" + feedback + "\n직전 응답\n"
    return "설명, Markdown 울타리와 도구 호출 없이 지정한 형식의 결과만 출력합니다.\n\n" + FORMAT[arm] + reuse + "\n\n" + request + "\n"


def credit_oracle(amount, member):
    if not member:
        return 0
    return 12000 if amount >= 100000 else 6000 if amount >= 60000 else 0


def oracle(task, stage, amount, member, coupon):
    # Independent imperative arithmetic. No candidate parser, module, or runtime is imported.
    if amount <= 0:
        return {"value": 0}
    if amount > 2_000_000_000:
        value = amount + 500_000_000
        return {"failure": "overflow"} if value > 2_147_483_647 else {"value": value}
    total = amount - credit_oracle(amount, member)
    changed = stage == "edit"
    if task == "order":
        total -= 3000 * int(coupon and total >= (72000 if changed else 70000))
        total += 2500 * int(total < (57000 if changed else 55000))
    else:
        total -= 1800 * int(coupon and total >= (42000 if changed else 40000))
        total += 1100 * int(total <= (32000 if changed else 30000))
    return {"value": total}


def cases(task, stage):
    inputs = set()
    for member, coupon in itertools.product((False, True), repeat=2):
        amounts = {0, 1, 59999, 60000, 99999, 100000}
        # Actual boundaries of both versions, plus endpoints for regression.
        if task == "order":
            amounts.update({54999, 55000, 56999, 57000})
            if coupon:
                bounds = (76000, 78000) if member else (70000, 72000)
                amounts.update(x + delta for x in bounds for delta in (-1, 0))
        else:
            amounts.update({30000, 30001, 32000, 32001})
            if coupon:
                amounts.update({39999, 40000, 41999, 42000})
        inputs.update((amount, member, coupon) for amount in amounts)
    inputs.update({(-2147483648,False,False),(-1,True,True),(2_000_000_000,True,False),
                   (2_000_000_001,False,False),(2147483647,True,True)})
    return [dict(caseId=f"case_{i}",function="evaluate",arguments=[a,m,c],
            expected=oracle(task,stage,a,m,c),unchanged=oracle(task,"new",a,m,c)==oracle(task,"edit",a,m,c))
            for i,(a,m,c) in enumerate(sorted(inputs),1)]


@dataclass
class Ast:
    index: int = 0

    def node(self, op, **data):
        self.index += 1
        return dict(id=f"n{self.index}", op=op, **data)

    def arg(self, name):
        return self.node("arg", parameter=name)

    def const(self, value):
        return self.node("const", type="bool" if type(value) is bool else "i32", value=value)

    def binary(self, op, left, right):
        return self.node(op, left=left, right=right)

    def branch(self, condition, yes, no):
        return self.node("if", condition=condition, **{"then":yes,"else":no})


def entry(body, library=False):
    parameters = [dict(id="amount",type="i32"),dict(id="member",type="bool")]
    if not library:
        parameters.append(dict(id="coupon",type="bool"))
    return dict(id="credit" if library else "evaluate",name="Credit" if library else "Evaluate",
                parameters=parameters,returns="i32",effects=[],failures=[] if library else ["overflow"],body=body)


def library_function():
    a = Ast()
    comparison = lambda value: a.binary("le",a.const(value),a.arg("amount"))
    rules = a.branch(comparison(100000),a.const(12000),a.branch(comparison(60000),a.const(6000),a.const(0)))
    return entry(a.branch(a.arg("member"),rules,a.const(0)), library=True)


def document(functions, contract=False):
    if contract:
        functions = [dict({k:v for k,v in fn.items() if k not in ("body","failures")},allowedFailures=fn["failures"])
                     for fn in functions]
    return dict(schemaVersion="0.1",moduleId="economy_study",functions=functions)


def decode_sexp(text):
    if len(text) > 256_000:
        raise ValueError("Expression text is too long")
    tokens = iter(re.findall(r"[^\s()]+|[()]",text))
    ast = Ast()
    arity = {"add":2,"sub":2,"mul":2,"eq":2,"lt":2,"le":2,"if":3,"credit":2}

    def parse(depth):
        if depth > 32 or ast.index >= 512:
            raise ValueError("Expression limit")
        token = next(tokens,None)
        if token == "(":
            operation = next(tokens,None)
            if operation not in arity:
                raise ValueError("Unknown S-expression operator")
            args = [parse(depth+1) for _ in range(arity[operation])]
            if next(tokens,None) != ")":
                raise ValueError("Incorrect S-expression arity")
            if operation == "if":
                return ast.branch(*args)
            if operation == "credit":
                return ast.node("call",function="credit",args=args)
            return ast.binary(operation,*args)
        if token in ("amount","member","coupon"):
            return ast.arg(token)
        if token in ("true","false"):
            return ast.const(token=="true")
        if token and re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})",token) and -2**31 <= int(token) < 2**31:
            return ast.const(int(token))
        raise ValueError("Invalid S-expression atom")

    body = parse(1)
    if next(tokens,None) is not None:
        raise ValueError("Trailing S-expression text")
    return document([entry(body)])


def no_duplicates(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON property")
        result[key] = value
    return result


def candidate(text, arm, library):
    program = decode_sexp(text) if arm == "E" else json.loads(text, object_pairs_hook=no_duplicates)
    if not isinstance(program, dict) or set(program) != {"schemaVersion","moduleId","functions"} or not isinstance(program["functions"],list) or len(program["functions"]) != 1:
        raise ValueError("Expected one candidate entry in an AIR 0.1 document")
    if arm in "DE":
        stack = [program["functions"][0]]
        found = False
        while stack:
            value = stack.pop()
            if isinstance(value,dict):
                found |= value.get("op") == "call" and value.get("function") == "credit"
                stack.extend(value.values())
            elif isinstance(value,list):
                stack.extend(value)
        if not found:
            raise ValueError("The mandatory library call was omitted")
        program["functions"].append(library)
    return program
