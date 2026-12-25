# 복합 주문 AIR 정준화와 바이너리 수렴

복합 주문 원본 40개에 두 규칙군을 적용해 직접 CIL과 Wasmtime 경로를 비교했습니다. 원본 AIR, 고정 오라클과 기능 005 및 006의 이전 증거 해시를 보존했습니다. [원본 잠금](original-lock.json) [기능 명세](../../../specs/007-shared-semantic-normalization/spec.md)

## 기준선 17종의 동일 분할

실제 PE에서 추출한 메서드와 WASM에서 디코딩한 명령을 포함해 네 분할을 시행 ID끼리 대조했습니다. 비교 780쌍 전체가 일치했습니다. 17개 그룹의 모든 ID, 대표 AIR, CIL 분기의 실제 타깃과 WASM 구조를 별도로 기록했습니다. [17개 그룹의 분류와 파일](classification.md)

## 규칙군과 적용 근거

첫 단계는 모든 반환 잎이 상수인 조건식을 대상으로 합니다. 호출 없이 계산하는 식에서 bool 입력 조합과 부호 있는 i32의 전체 영역을 검사합니다. 조건의 두 affine 식의 차로 부등식이 바뀌는 정수 경계를 계산합니다. 등식은 정수 해를 분리합니다. 각 영역에서 조건이 고르는 분기만 기호 계산하고 같은 결과를 내는 인접 구간을 합칩니다. 총액 식에 함께 들어 있는 등급 할인, 쿠폰, 배송비 결정 방식이 수렴했습니다. 총액 분기에서 발생한 구조 차이가 남았습니다. [첫 단계 소스 커밋 및 수치](results.json)

두 번째 단계는 조건식으로 시작하는 순수한 함수 본문에서 동일한 방식으로 결과의 상수항과 기울기를 추적합니다. 각 선택 경로의 checked 중간값에 대해 구간 양 끝을 검사합니다. 중간값이 i32를 벗어날 가능성이 있으면 해당 후보를 포기합니다. 출력 잎에는 상수나 기울기 1의 표현만 씁니다. 각 원본이 계산한 순서대로 기호 계산한 뒤 안전성을 증명한 경우에만 새 분기 구조를 방출합니다. 호출이 들어 있는 후보를 건너뛰므로 호출 순서와 외부 효과를 그대로 유지합니다. [공유 방출 규칙](../../../src/AIRSharp.Validation/CanonicalLowering.cs) [정준화 반례](../../../tests/AIRSharp.UnitTests/CanonicalLoweringTests.cs)

## 네 가지 산출물 지표와 그룹 이동

아래 수치는 실제 IL 명령, DLL 전체 바이트, WASM 명령, WASM 전체 바이트 네 지표에 공통으로 적용합니다. 교차군 고유 수는 두 군의 합집합입니다. 신뢰하는 원본 AIR의 고유 수는 전체 40입니다. 표현 감소율은 `1 − 고유 산출물 수 / 고유 원본 AIR 수`로 계산합니다. [해시, 전수 비교 및 그룹 이동](results.json)

| 단계 | 동일 문장 고유 수 및 일치 쌍 | 동치 문장 고유 수 및 일치 쌍 | 교차 일치 쌍 | 전체 고유 수 및 일치 쌍 | 전체 표현 감소율 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 기능 005 및 006 기준선 | 12종, 15/190 | 10종, 26/190 | 28/400 | 17종, 69/780 (8.85%) | 57.5% |
| 상수 결정식 | 2종, 171/190 | 3종, 98/190 | 270/400 | 3종, 539/780 (69.10%) | 92.5% |
| 전체 affine 식 | 1종, 190/190 | 1종, 190/190 | 400/400 | 1종, 780/780 (100%) | 97.5% |

첫 단계의 33건은 순액에 선택한 배송비를 더하는 공통 구조로 수렴했습니다. P09, P11, P14, P16, R11은 분기에서 전체 총액을 선택하는 구조로 남았습니다. P18, P20은 같은 전체 총액 분기를 사용하며 순액 비교 방향과 암 배치가 달랐습니다. 두 번째 단계에서는 세 그룹 모두 같은 부호 있는 입력 구간의 결과로 수렴했습니다. 원본 정규 JSON은 40종을 유지했습니다. 내부 방출용 AIR를 다시 승인하고 멱등성을 검증했습니다. [최종 방출 CIL](representatives/final-order.il) [최종 방출 WASM](representatives/final-order.wasm.txt) [멱등성 40개 결과](idempotence.json)

## 부호, checked 실패 및 적용 한계

원본과 최종 AIR는 독립 기대값에 대조합니다. 기능 005의 80입력에는 네 가지 bool 조합과 금액 경계 및 i32 극단값이 포함됩니다. 새 경계 사례에서는 `x + 1 - 1`의 중간 오버플로와 선택하지 않은 경로의 지연 평가를 따로 검사합니다. 본 실험의 i32 구간 분석에서 합류한 결과는 이 코호트와 지원 범위에 한정합니다. 후보당 최대 정수 인수 1개, bool 인수 4개, 분할 시도 128회와 함수당 기호 평가 100,000회를 적용합니다. 잠재 오버플로, 비선형 곱, 호출, 변환 한도를 초과하는 식은 증명의 대상에서 제외합니다. 유한 격리 테스트의 행동 일치율로 임의 AIR의 동치를 증명할 수 없습니다. Wasm 연료 등 호스트 자원 사용량은 최적화에 따라 달라질 수 있습니다. [격리 경계 결과](boundaries.json) [원본 복합 주문 오라클](../../../specs/005-prompt-binary-reproducibility/fixtures/cases.json)

복합 주문 3,200입력과 수수료 320입력에서 원본 참조, 격리 CIL, Wasmtime과 독립 기대값 및 이전 CIL 실행 결과가 모두 일치했습니다. P18은 첫 실행에서 격리 환경 오류 AIR5002를 반환했고 독립 재시도에서 80입력을 통과했습니다. 원래 오류와 재시도 기록을 함께 보존했습니다. 동일 AIR의 독립 재빌드 20회는 네 지표에서 각각 190/190쌍이 일치했습니다. 내부 정준화 40/40건이 재승인과 두 번째 정준화에서 그대로 유지됐습니다. 격리 반례 9건, xUnit 46건, 기능 001 검사 102건과 확장 오라클 148입력, 기능 003 양성 30건과 거부 기준 20건을 통과했습니다. [실측 결과](results.json) [회귀 환경과 상태](environment.json)

## 재현 절차와 보존 자료

Windows x64의 PowerShell과 기존 .NET SDK 및 WSL Ubuntu 격리를 사용했습니다. 기능 005, 006의 로컬 아티팩트 디렉터리를 보존한 프로젝트 루트에서 아래 명령을 실행합니다. 각 출력 위치는 이미 사용하지 않은 경로로 지정합니다. 첫 규칙군의 빌드는 `7534cca`와 동일한 트리에서 진행합니다. 기준선과 최종 단계의 스크립트는 보존 자료의 SHA-256을 확인합니다. [실행 환경 및 회귀 수치](environment.json) [재실험 스크립트](../../../scripts/replay-normalization-study.py)

```powershell
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
dotnet build AIRSharp.sln -c Release --no-restore
dotnet build scripts/experiments/prompt-binary/Probe.csproj -c Release --no-restore
python -B scripts/replay-normalization-study.py baseline --output artifacts/007-new/baseline
# Run this build step with the 7534cca compiler.
python -B scripts/replay-normalization-study.py build --output artifacts/007-new/decision
# Rebuild the compiler at the affine revision before running these.
python -B scripts/replay-normalization-study.py conformance --control --output artifacts/007-new/affine
python -B scripts/replay-normalization-study.py conformance --cohort fee --output artifacts/007-new/fee
dotnet test AIRSharp.sln -c Release --no-build
python -B tests/acceptance/acceptance.py --phase all --output artifacts/007-new/core
./scripts/test-external-references.ps1 -Output artifacts/007-new/external -IncludeRejections
```

[실행별 원래 영수증과 실제 바이너리](../../../artifacts/normalization-007-verified/)
