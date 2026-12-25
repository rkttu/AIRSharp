# Seed fixtures

이 디렉터리는 구현 전에 고정하는 인수 입력의 초안입니다. 구현 완료를 증명하는 실행 로그가 아닙니다.

- sample.air.json: Add, Choose, Less 세 함수. checked 산술, 내부 호출, lazy if, signed 비교
- sample.contract.json: 세 함수의 승인 서명 및 허용 실패
- sample.cases.json: 독립 기대값 10건. 프로젝트 소유자가 승인한 뒤 보호 경로에 둡니다.
- invalid-type.air.json: 구조 스키마는 통과하나 반환 타입이 불일치 (AIR2001)
- invalid-op.air.json: 구조 스키마 위반 (AIR1001)
- invalid-recursion.air.json: 구조 스키마는 통과하나 재귀 호출 (AIR2003)
- invalid-contract.air.json: 구조 스키마는 통과하나 보호 계약 위반 (AIR3002)
- invalid-failures.air.json: 구조 스키마는 통과하나 추론한 overflow 실패를 명시하지 않음 (AIR3003)

예제 10건과 무효 샘플 5건은 시드입니다. SC-001/SC-002의 최소 코퍼스 규모를 충족하려면 작업 단계에서 추가 사례를 작성하고 별도 승인을 거칩니다. JSON Schema 검사는 의미 검사의 대체가 아닙니다.
