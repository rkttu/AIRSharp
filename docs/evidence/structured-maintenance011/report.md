# QuoteDesk 구조 편집과 유지보수 비용 실측

기능 009의 QuoteDesk 정책 2에 네 가지 편집을 순서대로 적용했습니다. 새 CIL 정책 3으로 다시 빌드한 두 화면 모두 저장·재시작과 PDF를 포함한 인수 기준을 통과했습니다. 별도 독립 반복에서 구조 편집은 승인 범위를 줄였고, 이번 네 변경의 누적 시간과 추정 토큰 비용은 줄지 않았습니다. [실행 파일과 편집 예시](../../../specs/011-structured-air-maintenance/quickstart.md) [전체 원장](results.json)

## 실제 계산 편집과 발행본 보존

| 순서 | 적용 연산과 정책 | 샘플 견적 합계 |
| --- | --- | ---: |
| 기존 정책 2 | VIP 15%, 무료 배송 경계 100,000원 | 136,950원 |
| 1 | SetConstant로 VIP 18% | 132,000원 |
| 2 | ReplaceCondition으로 무료 배송 경계 120,000원 | 132,000원 |
| 3 | InsertBranch로 100,000원 이상 주문의 선택 쿠폰 공제액 5,000원 | 133,100원 |
| 4 | ReplaceFunction으로 배송비를 부가세 대상에서 제외 | 132,800원 |

세 번째 편집은 `if 100000 <= 할인후원금 then 5000 else 기존쿠폰식`을 기존 쿠폰 선택 분기에 삽입했습니다. 승인한 기존 `else` 구조가 그대로 들어 있음을 비교했습니다. 64건씩 두 화면에서 재시작 시 정책 1 발행본 145,200원과 정책 2 발행본 136,950원을 복원했습니다. 새로운 정책의 신규·복제·수정본은 132,800원이었습니다. 기존 견적 저장 응답 전체를 변경 전과 대조했습니다. PDF 네 건의 한글, 날짜, 품목과 금액을 렌더링해 확인했습니다. 검증에는 별도 저장 경로를 사용했습니다. [앱 검증과 DLL 해시](app-proof.json) [실제 분기 편집](stage-3-example.json) [대화형 수정 PDF](../../../artifacts/structured-maintenance-011/qa/conversation/revision-quote.pdf) [Spec Kit 수정 PDF](../../../artifacts/structured-maintenance-011/qa/speckit/revision-quote.pdf)

기능 009에서 보존한 기존 실행 파일의 정책 1→2 흐름도 변경된 검증 도구로 다시 실행했습니다. 대화형과 Spec Kit 화면은 각각 28건을 통과했습니다. [기존 앱 회귀 영수증](legacy-app-qa.json)

## 권한과 실패 경계

SetConstant, ReplaceExpression, ReplaceCondition, InsertBranch, ReplaceFunction의 대상 이름과 기존 구조를 별도의 SHA-256 승인 파일에 고정했습니다. 대상의 결과 타입을 비교한 뒤 정상 AIR 검증 및 격리 인수를 실행합니다. AddDependency는 실제 기능 003의 승인된 로컬 DLL 및 잠금 NuGet에 각각 연결해 케이스 5건씩을 통과했습니다. QuoteDesk 정책 3은 기존 승인 범위의 내부 AIR.dll을 사용합니다. UpdateContract는 해시가 고정된 새 계약으로 전이하며 공개 시그니처와 효과를 유지하고 실패 허용 범위를 좁힐 수 있습니다.

오래된 원본과 대상, 잘못된 타입과 권한, 중복 및 조상 충돌, ABI 변경, 실패 승인 확대, 의존성 DLL 변조를 거부했습니다. 잘못된 오라클에서는 묶음을 게시하지 않았고, 올바른 고정 오라클로 같은 출력 이름을 사용해 복구한 뒤 덮어쓰기를 거부했습니다. DLL 변조 시 기존 게이트의 실제 진단은 AIR3001을 반환했습니다. 처음 작성한 음성 테스트의 예상 코드인 AIR3004를 이에 맞게 정정했습니다. 도구 회귀 17건과 기존 .NET 테스트 46건을 통과했습니다. [회귀 영수증](results.json) [도구 구현](../../../scripts/air_edit.py)

## 변경별 실측과 품질

GPT-6.2 Sol low 임시 스레드 36개를 사용했습니다. 기존 AIR 방식과 구조 편집은 각 단계에 4회씩, 기능 010의 상수 편집은 첫 단계에 4회 배정했습니다. 전체 함수 작성도 대상 함수 하나의 본문만 요청했고, 두 방식에 같은 기준 본문과 계약을 주었습니다. 시작 배정은 8대 8로 맞췄으며 동시 시작 시 실제 먼저 요청한 횟수는 9대 7이었습니다. 모든 결과가 최초 통과했고 재시도는 없었습니다. 실제 QuoteDesk HTTP 1,548건과 격리 참조·CIL·Wasmtime 304건에서 모두 일치했습니다. [원시 시행 및 도구 영수증](../../../artifacts/structured-maintenance-011/trials/) [사전 등록 기준](../../../specs/011-structured-air-maintenance/spec.md)

| 변경 | 기존 전체 본문 토큰·초 | 구조 편집 토큰·초 | 동일 캐시 기준 기존·구조 USD |
| --- | ---: | ---: | ---: |
| 상수 | 23,560 / 10.97 | 23,550 / 10.70 | 0.003552 / 0.003395 |
| 조건 | 23,554 / 11.44 | 23,573 / 11.70 | 0.003508 / 0.003618 |
| 분기 추가 | 23,625 / 13.21 | 23,673 / 13.78 | 0.003968 / 0.004310 |
| 함수 교체 | 23,561 / 8.88 | 23,576 / 9.79 | 0.003426 / 0.003487 |
| 기능 010 상수 대조 | 23,565 / 11.59 | 해당 없음 | 0.003450 |

토큰은 입력과 전체 출력의 합이며 추론 토큰은 출력에 이미 포함됩니다. 시간은 모델과 승인·빌드·격리·QuoteDesk 검증을 합쳤습니다. 이번 변경에서 새 형식으로 줄어든 상수 응답은 평균 40바이트에서 12바이트가 됐지만 함수 교체의 응답은 15바이트에서 26바이트로 늘었습니다. 최초 통과율이 각 군에서 같았으며 충돌 예방은 별도 음성 시험으로 확인했습니다.

## 누적 비용과 회수 판단

| 네 변경을 모두 수용한 1회 기준 | 기존 전체 본문 | 구조 편집 |
| --- | ---: | ---: |
| 입력·출력 평균 토큰 | 94,299.75 | 94,371.00 |
| 평균 경과 시간 | 44.50초 | 45.97초 |
| 관측 캐시 추정 비용 | $0.04364 | $0.05919 |
| 동일 캐시량 추정 비용 | $0.01445 | $0.01481 |
| 캐시 없는 추정 비용 | $0.18956 | $0.18991 |

기존 방식의 누적 시간 범위는 42.03~51.51초, 구조 방식은 41.58~54.60초였고 표준편차는 각각 4.68초, 5.85초였습니다. 원시 캐시 읽기는 각각 307,200과 275,200토큰이었습니다. 관측 비용 차이 $0.01556 가운데 약 $0.01520은 이 캐시량 차이로 설명합니다. 동일 캐시 기준 비용 차이는 약 $0.00036입니다. 가정한 입력·캐시·출력 단가는 기능 008과 같습니다. 캐시 쓰기는 0토큰이었으며 실제 계정 청구액은 확인하지 못했습니다. [토큰과 단가 민감도](results.json) [기능 008 단가 근거](../library-economics008-method.md)

편집기 회귀 및 승인 게이트를 포함한 일회성 사전 확인은 약 36초였습니다. 명세 커밋에서 편집기 구현 커밋까지의 작업 창은 232초였으며 순수 인건비를 따로 계측하지 못했습니다. 이번 전체 변경의 구조 방식은 관측·동일·미사용 캐시 가정에서 모두 비용이 높았고 동작 확인을 포함한 시간도 늘었습니다. 측정한 준비 비용과 추가 준비 15분 및 60분 가정에서 누적 손익분기점을 산출하지 못했습니다. 표본은 방식당 네 묶음이며, 단계별 이전 입력을 고정했으므로 모델이 작성한 코드를 연속으로 넘길 때의 드리프트는 이 실험에서 측정하지 않았습니다.

## 로컬 재현 경로

실행에는 .NET 10 SDK, WSL Ubuntu, Edge와 Node가 필요합니다. 기능 009 정책 1·2의 보존 산출물을 준비하고, 기존 저장 폴더와 분리된 새 테스트 아티팩트 경로를 사용합니다. 모델 재측정에서는 새 Codex 임시 스레드를 사용하고, 모델을 호출하지 않는 검증에는 아래 단계 중 `benchmark.py` 명령을 건너뜁니다. Windows에서 실행할 파일과 기존·수정 견적 PDF는 [실행 안내](../../../specs/011-structured-air-maintenance/quickstart.md)에 있습니다.

```powershell
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$base = 'artifacts/structured-011-new'
dotnet publish samples/quote-app-study/Host/QuoteDesk.csproj -c Release --no-restore -o artifacts/structured-maintenance-011-host
python -B scripts/experiments/structured-maintenance/prepare.py freeze $base
python -B scripts/experiments/structured-maintenance/prepare.py sequence $base
python -B scripts/experiments/structured-maintenance/benchmark.py freeze $base
python -B scripts/experiments/structured-maintenance/benchmark.py run $base
python -B scripts/experiments/structured-maintenance/regression.py artifacts/structured-011-regression-new $base
```

앱 빌드와 브라우저 명령은 [로컬 인수 재현 절차](replay-app.ps1)에서 순서대로 실행할 수 있습니다.
