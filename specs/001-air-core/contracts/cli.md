# CLI Contract (proposed)

Executable name: `air`. 실제 구현 전의 인터페이스입니다. 모든 경로는 명시적으로 전달합니다.

## Commands

```sh
air validate sample.air.json --contract sample.contract.json --approved-sha256 SHA256 --json
air build sample.air.json --contract sample.contract.json --approved-sha256 SHA256 --backend csharp --out artifacts/csharp-build-001 --json
air build sample.air.json --contract sample.contract.json --approved-sha256 SHA256 --backend cil --out artifacts/cil-build-001 --json
air compare --before old.air.json --after new.air.json --json
air conformance sample.air.json --contract sample.contract.json --approved-sha256 SHA256 --cases sample.cases.json --approved-cases-sha256 SHA256 --out artifacts/conformance-001 --json
```

SHA256은 승인자가 별도로 확보한 64자리 소문자 16진수 값입니다. 후보가 생성하는 값으로 대신하지 않습니다. compare는 양쪽 문법 및 타입을 검사하지만 승인 계약을 생략할 수 있는 정보 조회 기능입니다. 승인 또는 게시 권한을 부여하지 않습니다.

validate는 읽기 전용입니다. build는 검증 및 API/IL 게이트에 통과한 새 빌드 디렉터리를 만들며 기존 디렉터리는 덮어쓰지 않습니다. build는 코드의 실행 적합성이나 인수 완료를 주장하지 않습니다. conformance는 독립 실행 환경에서 두 백엔드와 참조 평가기를 비교하며 보호된 코퍼스 기대 해시를 검사합니다.

## Exit status

| Code | Status |
| --- | --- |
| 0 | 요청한 작업 성공 |
| 2 | 문법, 스키마, 타입, 참조, 자원 한도 오류 |
| 3 | 승인 해시 또는 계약 오류 |
| 4 | 외부 도구, 컴파일, IL 검사, 게시 실패 |
| 5 | 차분 검사 또는 인수 실패, 실행 환경 미확인 |

여러 검사 단계에서 오류가 생기면 선행 단계의 오류로 종료합니다. 실행 도구 자체의 예상치 못한 종료는 오류로 처리합니다.

## JSON diagnostics

```json
{
  "status": "error",
  "diagnostics": [{
    "code": "AIR2001",
    "severity": "error",
    "message": "Function body type does not match return type.",
    "path": "/functions/0/body",
    "functionId": "add",
    "nodeId": "bad"
  }]
}
```

diagnostics는 입력 오류 위치의 JSON Pointer를 사용합니다. 관련 functionId 및 nodeId가 없으면 생략합니다. 실패 상태에서는 신규 승인 산출물 경로를 반환하지 않습니다. 메시지는 변경할 수 있지만 오류 코드 분류는 v0.1에서 유지합니다.

| Code | Meaning |
| --- | --- |
| AIR1001 | JSON 파싱, 중복 속성, 지원하지 않는 문법 또는 버전 |
| AIR1002 | 입력 및 자원 한도 위반 |
| AIR2001 | 타입 또는 호출 인자 불일치 |
| AIR2002 | 중복 ID/이름 또는 잘못된 참조 |
| AIR2003 | 호출 그래프 순환 |
| AIR3001 | 신뢰하는 승인 해시 불일치 또는 누락 |
| AIR3002 | 승인 시그니처, 효과, 함수 집합 불일치 |
| AIR3003 | 실패 선언/허용 정책 불일치 |
| AIR4001 | 생성 또는 빌드 도구 실패 |
| AIR4002 | ILVerify, 공개 API, 허용 참조 또는 명령 검사 실패 |
| AIR4003 | 출력 디렉터리 충돌 또는 게시 실패 |
| AIR5001 | 인수 기대값 또는 경로 간 결과 불일치 |
| AIR5002 | 격리 환경 미확인, 실행기 실패 또는 타임아웃 |

## Output directory

성공한 build 디렉터리에는 `module.dll`, `receipt.json`, C# 백엔드인 경우 `generated.cs`가 존재합니다. ILVerify와 API/참조 검사 결과를 receipt에 기록합니다. 빌드 완료 상태와 독립 인수 검사 완료 상태를 구분합니다.

해시와 결과의 표현은 data-model.md에 따릅니다. 외부 명령 진단에는 로컬 비밀이나 불필요한 경로를 포함하지 않습니다. 보호 정책과 코퍼스는 CLI가 수정하지 않습니다.
