# Data Model and Execution Semantics

## 1. Document and identities

이 문서는 공통 의미 모델의 규범 초안입니다. JSON 필드명은 기준 정규 코덱의 매핑을 나타냅니다. 다른 코덱도 타입, 노드 ID, 순서와 실패 선언을 동일하게 복원해야 하며, 별도 의미를 부여하지 않습니다. 형식 비교는 [002 명세](../002-air-agent-representations/spec.md)를 참조합니다.

AIRModule.schemaVersion은 정확히 `0.1`입니다. AIRModule.moduleId는 ASCII 소문자, 숫자, 밑줄로 이루어진 안정적인 식별자이며 첫 글자는 소문자입니다. 1~64자입니다. 모든 JSON 객체는 알 수 없는 속성과 중복 속성을 허용하지 않습니다. JSON Schema는 구조만 검사합니다. 참조, 정책, 자료형, 중복 속성 및 한도는 의미 검증기가 별도로 검사합니다.

Function.id는 모듈 안에서 고유합니다. Function.name은 CLR 공개 메서드 이름이자 C# 식별자입니다. 대문자로 시작하고 ASCII 영문자와 숫자로 이루어진 1~64자이며 `AirExports`는 예약합니다. 이름은 대소문자를 구분하여 고유합니다. 매개변수는 순서가 있는 배열입니다. Parameter.id는 함수 안에서 고유하고, Parameter.type은 i32 또는 bool입니다. Parameter.name은 따로 두지 않고 백엔드가 위치에 따라 안전한 이름을 생성합니다. Expression.id는 함수 안의 전체 표현식 트리에서 고유합니다. ID가 같은 노드를 공유하지 않습니다.

모든 함수를 `AIRSharp.Generated.AirExports`의 public static 메서드로 출력합니다. Function.name, 매개변수 타입 순서, 반환 타입이 승인 계약과 정확히 일치합니다. CLR 매핑은 i32 = System.Int32, bool = System.Boolean입니다.

## 2. Function and Expression

Function.effects는 항상 빈 배열입니다. Function.failures는 [] 또는 ["overflow"]이며 중복을 허용하지 않습니다. 선언된 실패는 승인된 allowedFailures의 부분집합이어야 합니다. 실제 정적 추론 실패 집합도 Function.failures의 부분집합이어야 합니다. 계약은 실패 선언을 넓히는 권한을 후보에 부여하지 않습니다.

모든 표현식에는 id와 op가 있습니다. type은 검증기가 계산하며 후보가 결과 타입을 자기 선언하지 않습니다.

| op | 추가 필드 | 반환 타입 및 제약 |
| --- | --- | --- |
| const | type, value | i32 정수 또는 bool. 값과 타입 일치 |
| arg | parameter | 현재 함수의 매개변수 ID 참조 |
| add, sub, mul | left, right | i32 × i32 → i32 |
| eq | left, right | 같은 원시 타입끼리 비교 → bool |
| lt, le | left, right | i32 × i32 → bool |
| if | condition, then, else | condition bool, 양쪽 분기 타입 동일 |
| call | function, args | 동일 모듈의 Function.id, 정확한 인자 수 및 타입 |

Function.body의 결과 타입과 Function.returns는 정확히 일치합니다. 승인 정책과 일치하는 순방향 내부 호출은 허용합니다. 그래프의 모듈 내부 호출 순환은 도달 가능성과 관계없이 거부합니다. 외부 호출 필드는 없으며 동적 호출, 임의 C# 및 CIL은 허용하지 않습니다.

## 3. Normative evaluation semantics

- i32 값의 범위는 -2147483648 이상 2147483647 이하입니다. 암묵적 수치 변환과 문자열 변환을 수행하지 않습니다.
- 상수와 인자 참조는 그 값 자체를 반환합니다.
- 산술은 왼쪽, 오른쪽 순서로 평가합니다. add/sub/mul의 수학적 결과가 i32 범위를 벗어나면 즉시 overflow로 종료합니다.
- 비교는 왼쪽, 오른쪽 순서로 평가합니다. signed 정수 비교 및 bool 동등 비교를 지원합니다.
- if는 condition을 평가한 후 결과에 따라 then 또는 else 중 하나만 평가합니다. 선택하지 않은 분기는 실행하지 않습니다. 정적 검사는 두 분기 모두 검사합니다.
- call은 인자를 배열 순서대로 평가하고 새로운 함수 호출 프레임에서 대상의 본문을 평가합니다. 첫 실패를 전파하며 이후 연산을 수행하지 않습니다.
- 정적 실패 추론은 보수적인 합집합입니다. add/sub/mul은 상수의 실제 값과 관계없이 overflow를 포함합니다. if는 양쪽 분기를 포함하고 call은 피호출 함수의 추론 실패를 포함합니다. 실제로 실행되지 않거나 오버플로 불가능한 산술도 선언이 필요할 수 있습니다. v0.1은 정밀 범위 분석을 하지 않습니다.
- 참조 실행기는 각 노드 평가 및 호출에 대한 예산을 계수합니다. 자원 한도 초과는 업무상 overflow와 구분되는 harness-error입니다.

## 4. ApprovedContract

ApprovedContract.schemaVersion, moduleId는 IR과 일치합니다. functions 배열은 함수 ID, name, parameters(순서/ID/type), returns, effects, allowedFailures를 기록합니다. 두 문서의 함수 ID 집합, 이름, 매개변수(ID 및 타입 포함), 반환 타입, 효과가 정확히 일치해야 합니다. approved allowedFailures는 [] 또는 ["overflow"]입니다.

보호 계약의 원시 SHA-256을 외부 기대값과 대조합니다. CRLF 및 공백 변경도 새 원시 해시를 만들므로 재승인이 필요합니다. 기대값은 후보로부터 생성하거나 후보 안에서 취하지 않습니다. 문서 서명 또는 정책 저장소의 인증은 운영 하네스 책임입니다.

승인 계약은 API 및 허용 실패를 검증하며 업무 결과의 모든 정확성을 표현하지 않습니다. 인수 코퍼스가 이를 보완합니다.

## 5. Resource limits

- IR 및 계약 각각 UTF-8 최대 256 KiB, BOM 없음.
- 모듈 함수 수 1~64개, 함수별 인자 0~16개.
- 전체 표현식 노드 수 모듈 기준 최대 4096개, 한 함수 최대 512개.
- 루트 표현식 깊이 1, 최대 32. JSON 파서 중첩 최대 128.
- 인자와 입력 문서의 배열은 원래 순서를 보존합니다. 함수와 계약 항목 순서는 계약 비교 결과에 영향을 미치지 않습니다.
- 참조 평가 예산 100,000개 노드/호출 방문, 제한된 실행기의 개별 테스트 기본 시간 한도 2초. CI에서 호스트별 메모리/프로세스 상한을 고정하며 한도 부재 시 미수용으로 처리합니다.

## 6. Canonicalization

구조·타입 검사에 성공한 공통 모델만 정규 JSON으로 직렬화합니다. 기준 JSON 입력뿐 아니라 승인된 다른 코덱의 동일 모델도 같은 정규 바이트와 의미 해시를 생성합니다. 객체 키를 ordinal 정렬하고 배열 순서를 유지합니다. 공백, 줄바꿈, BOM 없이 UTF-8로 출력합니다. 현재 값은 ASCII 문자열, bool 및 i32 정수로 제한합니다. 정수는 10진수로 선행 0 없이 기록하고 -0은 0으로 정규화합니다. 입력 숫자 토큰에는 정수 표기만 허용하며 지수 및 소수점 표기는 거부합니다. 문자열 표기는 JSON 이스케이프를 해제한 실제 ASCII 문자 기준으로 출력합니다. 원본 SHA-256, 정규 SHA-256 및 함수 본문의 정규 SHA-256을 계산합니다. 함수 배열 재정렬은 모듈 정규 해시를 바꾸지만 개별 함수 비교는 ID로 수행합니다.

## 7. BuildReceipt and conformance

BuildReceipt에는 receiptVersion, IR 원시/정규 SHA-256, 계약 원시/정규 SHA-256, 승인 기대 해시, 도구 버전, backend, targetFramework, 단계별 판정, 진단, 산출물 상대경로/해시, 코퍼스 해시가 포함됩니다. 단계별 판정은 pass/fail/not-run입니다. 게시되지 않은 산출물은 승인 산출물로 기록하지 않습니다.

ConformanceCase: caseId, function(Function.id), arguments(타입이 일치하는 순서 배열), expected({"value": 정수 또는 bool} 또는 {"failure":"overflow"}). 두 가지 결과 형태는 상호 배타적입니다. 실제 어셈블리 호출 결과를 동일한 구조로 정규화합니다. 툴 오류, 예상하지 못한 예외, 타임아웃은 harness-error이며 예상 업무 실패와 동일시하지 않습니다.

이 문서는 v0.1 실행 의미의 규범 초안입니다. 예제 스키마 및 테스트와 충돌하면 승인 없이 의미를 해석해 변경하지 않습니다.
