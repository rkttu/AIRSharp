# Representation Profiles v1 (draft)

이 문서는 [001 공통 의미 모델](../../001-air-core/data-model.md)의 정보 보존 코덱을 정의합니다. 각 프로필은 별도의 어휘만 가지며 실행 의미는 하나입니다. 형식 식별자는 CLI에서 지정하며 모델이 임의로 변경할 수 없습니다. 프로필 버전 1과 모델 schemaVersion "0.1"을 혼동하지 않습니다.

## Cross-format requirements

- 공통 원시 입력은 UTF-8, BOM 없음, 최대 256 KiB입니다. 디코딩 전 파서 중첩 128, 디코딩 후 정규 출력 256 KiB 및 001의 노드·깊이 한도를 적용합니다. JSON 배열 및 텍스트 토큰 개수도 입력 바이트만큼 유한하게 제어합니다.
- 모든 필드는 필수입니다. 선택적 기본값 삽입, 자동 ID 발급, 알 수 없는 필드 무시 및 타입 변환을 허용하지 않습니다.
- ID 및 이름 규칙은 001과 동일합니다. 현재 문법의 ID, 이름과 타입 이름은 ASCII 범위입니다. 배열 순서와 피연산자 순서를 유지합니다.
- 정수는 정규화한 10진수 표기만 허용합니다. 입력 -0은 001과 동일하게 0으로 정규화하고, 소수 및 지수 표기를 거부합니다. bool은 true, false만 허용합니다.
- 파싱 종료 후 허용한 공백 외 잔여 토큰은 오류입니다. 각 코덱은 원시 입력 오류 위치와 가능한 경우 공통 경로/노드 ID를 반환합니다.
- 객체/역할 필드가 있는 프로필은 같은 역할을 두 번 선언할 수 없습니다. DSL은 메타프로그래밍, 사용자 정의 연산, 런타임 평가, 외부 파일 include를 지원하지 않습니다.

## A - json-object-v1

[001 JSON Schema](../../001-air-core/contracts/air-core.schema.json) 및 중복 속성을 확인하는 기준 코덱을 사용합니다. 객체 키 순서는 의미가 없고 배열의 순서는 의미가 있습니다. 비교 실험의 A는 minified JSON으로 통일합니다. 들여쓰기 버전은 부가 측정으로 분리합니다.

## B - json-tuple-v1

JSON 배열의 첫 요소가 태그입니다. 위치와 배열의 길이는 고정합니다. 이름과 ID, 타입, 키워드는 문자열이며 정수 및 bool 값만 해당 JSON 원시 타입을 씁니다.

```text
Module   = ["module","0.1",moduleId,[Function...]]
Function = ["fn",id,name,[[paramId,type]...],returns,[],[failure...],Expr]
Argument = ["arg",nodeId,paramId]
Constant = ["const",nodeId,type,value]
Binary   = [op,nodeId,leftExpr,rightExpr]
If       = ["if",nodeId,conditionExpr,thenExpr,elseExpr]
Call     = ["call",nodeId,functionId,[Expr...]]
```

op는 add/sub/mul/eq/lt/le, failure는 overflow입니다. 기능 001의 구조와 타입 검사를 별도로 적용합니다. 각 배열의 요소 수 및 위치를 정확히 검사합니다. 다른 태그와 후행 요소를 거부합니다. 배열 형태의 구문 제약 지원 여부는 모델별로 기록합니다.

## C - yaml-restricted-v1

YAML 1.2.2 기반 블록 매핑과 블록 시퀀스를 사용하되 의미는 JSON 객체 프로필과 같습니다.

허용 범위: 공백 두 칸 단위의 블록 구조, 단일 문서, 단일 줄의 ASCII plain scalar 또는 JSON 스타일 double-quoted 문자열, 버전 값을 위한 double quote, 빈 배열 `[]`. 시퀀스 표시 `- `를 정렬한 block mapping을 사용합니다. 주석, 문서 시작/끝 마커도 프로필에서 제외합니다.

다음 입력을 거부합니다.

- Alias/Anchor, explicit tag, merge key, directive 및 다중 문서
- Flow collection (빈 배열 [] 제외), block scalar, multiline scalar, single quote
- 중복 mapping key, 복합 key, 탭, 추가 속성
- 암묵적인 null, timestamp, 비표준 숫자/불리언 표기 및 버전을 숫자로 처리하는 입력

정수와 bool은 의미 모델에서 해당 타입이 요구하는 곳에만 허용합니다. `schemaVersion`은 반드시 double-quoted "0.1" 문자열입니다. 키, ID, 이름 등은 명시한 문자열 타입 및 어휘를 검사합니다. lexing 및 YAML 이벤트 단계에서 금지 요소를 확인하고, 파서의 임의 태그 생성 및 YAML 1.1 암묵 타입 처리를 사용하지 않습니다. 자동 string coercion을 금지합니다.

예제는 [sample.air.yaml](../fixtures/sample.air.yaml)입니다.

## D1 - sexpr-positional-v1

B와 같은 위치 기반 트리를 괄호로 표현합니다. 모든 ASCII 식별자는 atom이고, schemaVersion은 전용 위치의 리터럴 0.1입니다. 숫자와 bool 리터럴은 Constant.value의 타입 및 위치에서만 해석합니다. `(module ...)`의 마지막 위치는 함수 리스트이며 빈 리스트는 `()`입니다.

```lisp
(module 0.1 sample
  ((fn add Add ((a i32) (b i32)) i32 () (overflow)
    (add sum (arg left a) (arg right b)))))
```

문법은 B의 배열 구성을 일대일로 괄호 리스트로 변환한 형태입니다. 한 atom 이상의 안전한 ASCII 공백을 구분자로 사용합니다. 주석, dotted pair, reader macro, quote, escape, 일반 문자열 리터럴, Lisp evaluation을 허용하지 않습니다.

## D2 - sexpr-role-v1

D1의 AST를 이름 있는 역할로 표현합니다. 함수의 고정 위치 id/name 이후 필수 역할을 예제 순서로 하나씩 선언합니다. 바이너리 연산의 left/right와 if의 condition/then/else를 명시합니다. 역할은 고정 순서로 한 번만 나타날 수 있습니다.

```text
Module   = (module 0.1 moduleId Function...)
Function = (fn id name (params (paramId type)...) (returns type)
            (effects) (failures failure...) (body Expr))
Argument = (arg nodeId paramId)
Constant = (const nodeId type value)
Binary   = (op nodeId (left Expr) (right Expr))
If       = (if nodeId (condition Expr) (then Expr) (else Expr))
Call     = (call nodeId (function functionId) (args Expr...))
```

D1과 같은 원시 어휘 및 제한을 사용합니다. 역할 표기의 증가에 따른 토큰과 수정 정확도의 변화를 실험에서 D1과 구분합니다.

## E - air-dsl-v1

구문은 명령 종류와 역할을 표기하는 소형 함수형 DSL입니다. 미리 정의한 문법 이외의 사용자 정의 연산 및 임의 문장을 지원하지 않습니다.

```ebnf
module   = "module", "0.1", id, ";", fn, { fn };
fn       = "fn", id, name, "(", [ param, { ",", param } ], ")",
           "->", type, "effects", "[", "]", "fails",
           "[", [ "overflow" ], "]", "=", expr, ";";
param    = id, ":", type;
expr     = arg | constant | binary | cond | call;
arg      = "arg", "#", id, "(", id, ")";
constant = "const", "#", id, "(", type, ",", value, ")";
binary   = op, "#", id, "(", "left", "=", expr, ",",
           "right", "=", expr, ")";
cond     = "if", "#", id, "(", "condition", "=", expr, ",",
           "then", "=", expr, ",", "else", "=", expr, ")";
call     = "call", "#", id, "(", "function", "=", id, ",",
           "args", "=", "[", [ expr, { ",", expr } ], "]", ")";
op       = "add" | "sub" | "mul" | "eq" | "lt" | "le";
type     = "i32" | "bool";
value    = integer | "true" | "false";
```

id/name/integer는 001의 어휘를 사용합니다. 고정 문법 키워드와 식별자의 경계는 전체 토큰으로 판정합니다. ASCII 공간, LF/CRLF 및 탭은 토큰 구분에 사용할 수 있으며 주석이나 문자열 기능은 없습니다. 고정 순서의 역할 표기는 중복 또는 생략할 수 없습니다.

예제는 [sample.air](../fixtures/sample.air)입니다.

## Canonical and round-trip rule

모든 코덱은 동일한 공통 모델 M으로 복원합니다. 정규 JSON 직렬화를 C, 프로필 p의 인코더 E_p 및 디코더 D_p라고 하면 유효한 모델에서 다음 조건을 충족합니다.

```text
C(D_p(E_p(M))) == C(M)
SHA256(C(D_p(E_p(M)))) == SHA256(C(M))
```

구조적으로 동일한 모델의 정규화이지 서로 다른 프로그램의 행동 등가성 증명은 아닙니다. 양쪽 모듈이 001의 의미 및 승인 계약 검사를 통과해야 승인된 빌드 후보가 됩니다. 변환 명령 자체는 승인을 부여하지 않습니다.
