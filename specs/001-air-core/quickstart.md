# Quickstart (planned)

이 파일은 구현 후 승인 절차의 실행 예입니다. 현재 패키지는 명세만 포함하며 air 실행 파일은 제공하지 않습니다.

## 1. 사전 조건

.NET 10 SDK, 고정 버전의 ILVerify, 구현한 AIRSharp CLI, 독립 승인자가 제공한 계약 및 코퍼스 SHA-256이 필요합니다. 개발용 명세 샘플은 `fixtures/`에 있습니다. 생성 어셈블리는 별도의 제한된 환경에서 실행합니다.

## 2. Validate

```sh
cd specs/001-air-core/fixtures

# 승인자가 제공한 값을 환경 변수로 전달
test -n "$APPROVED_CONTRACT_SHA256" || exit 1

air validate sample.air.json \
  --contract sample.contract.json \
  --approved-sha256 "$APPROVED_CONTRACT_SHA256" --json
```

기대 결과: 성공 종료 0, 오류 진단 없음. `sample.air.json` 대신 `invalid-type.air.json`을 사용하면 AIR2001 및 종료 2가 기대됩니다.

승인 권한을 가진 개발자가 로컬에서 샘플 파일을 검토하고 해시를 얻는 용도로 macOS의 `shasum -a 256` 또는 Linux의 `sha256sum`을 사용할 수 있습니다. 구현 에이전트가 매번 현재 후보 계약을 해시하여 자동 승인하는 방식으로 사용하지 않습니다.

## 3. Build the two backends

```sh
air build sample.air.json --contract sample.contract.json \
  --approved-sha256 "$APPROVED_CONTRACT_SHA256" \
  --backend csharp --out artifacts/csharp-build-001 --json

air build sample.air.json --contract sample.contract.json \
  --approved-sha256 "$APPROVED_CONTRACT_SHA256" \
  --backend cil --out artifacts/cil-build-001 --json
```

기대 결과: 각 신규 디렉터리에 module.dll 및 receipt.json이 존재합니다. C# 경로에는 generated.cs도 존재합니다. ILVerify와 모든 정적 게이트가 통과해야 합니다. 이 단계만으로 인수 테스트 성공을 선언하지 않습니다.

## 4. Independent conformance check

```sh
test -n "$APPROVED_CASES_SHA256" || exit 1
air conformance sample.air.json --contract sample.contract.json \
  --approved-sha256 "$APPROVED_CONTRACT_SHA256" \
  --cases sample.cases.json \
  --approved-cases-sha256 "$APPROVED_CASES_SHA256" \
  --out artifacts/conformance-001 --json
```

기대 결과: 10개 seed 사례가 세 경로에서 일치합니다. 완전한 수용에는 SC-001/SC-002의 확대 코퍼스가 필요합니다.

- Add(3, 4) = 7
- Add(Int32.MaxValue, 1) = overflow
- Choose(false, Int32.MaxValue) = 0 (선택하지 않은 분기 미실행)
- Less(-1, 0) = true

격리 환경이 준비되지 않았거나 검증 도구가 실패하면 수용 완료로 기록하지 않습니다.

## 5. Review semantic change

```sh
air compare --before sample.air.json --after candidate.air.json --json
```

기대 결과: 함수 ID별 서명 및 본문 변화 목록. 이 명령 자체는 승인 권한이 없습니다.

## 6. Spec Kit integration

명세를 승인한 뒤 프로젝트의 Spec Kit 설치 버전에 맞춰 기능 경로를 선택합니다. `speckit.analyze`로 일관성을 검사하고 `speckit.implement`에서 tasks.md 순서대로 구현을 진행합니다. 사용자가 승인하기 전에는 명세/헌법을 바꾸지 않습니다.
