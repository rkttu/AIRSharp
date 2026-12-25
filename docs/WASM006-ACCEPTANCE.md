# Wasmtime 재실행과 WebAssembly 재현성

기능 005의 실험 결과를 `74c8d4a`로 확정한 뒤 기능 006을 구현했습니다. 기존 복합 주문 40건과 기능 004 수수료 40건을 SHA-256으로 대조하고 첫 응답 그대로 재실행했습니다. 양쪽 코퍼스 모두 40/40이 직접 WebAssembly로 빌드됐습니다. 복합 주문 3,200/3,200건과 수수료 320/320건의 Wasmtime 결과가 독립 오라클, 참조 실행기 및 이전 실제 격리 CIL 결과와 모두 일치했습니다. [기능 명세](../specs/006-wasm-backend/spec.md) / [복합 주문 CIL 실험](PROMPT-BINARY005-ACCEPTANCE.md) / [원본 잠금](evidence/wasm006/original-lock.json)

## 바이너리 고유값과 쌍별 일치율

아래 수치는 실제 WebAssembly 메서드 명령 바이트와 전체 `.wasm`에 각각 같습니다. 한 군은 190쌍, 교차 비교는 400쌍, 전체는 780쌍입니다. 강제 실행 실패나 최초 응답 누락은 없었습니다.

| 코퍼스 | 동일 문장 20건 | 동치 문장 20건 | 두 군 교차 | 합계 40건 |
| --- | ---: | ---: | ---: | ---: |
| 복합 주문 | 12종, 15/190 (7.89%) | 10종, 26/190 (13.68%) | 17종, 28/400 (7.00%) | 17종, 69/780 (8.85%) |
| 수수료 | 1종, 190/190 (100%) | 1종, 190/190 (100%) | 1종, 400/400 (100%) | 1종, 780/780 (100%) |

복합 주문은 원본과 정규 AIR 각각 40종에서 전체 WASM 17종으로 감소했습니다. 원본→WASM 감소율은 동일 문장군 40%, 동치 문장군 50%, 전체 및 교차 합집합 57.5%입니다. 수수료는 원본 28종, 정규 AIR 27종에서 WASM 1종으로 줄어 원본 기준 전체 감소율 96.43%를 기록했습니다. 수수료의 원본 기준 감소율은 동일군 93.75%, 동치군 93.33%입니다. 같은 AIR를 주문과 수수료에서 각각 20회 다시 빌드했으며 두 코퍼스에서 각각 190/190쌍의 전체 바이트가 일치했습니다. [실행 및 쌍별 집계](evidence/wasm006/summary.json)

## 실제 WASM에서 달라진 쿠폰 조건

주문 P01은 회원 여부로 100,000 또는 75,000을 선택한 뒤 `006d: i32.gt_s`와 조건식으로 쿠폰 자격을 확인합니다. P02는 `005f: i32.const 75000`과 `0063: i32.lt_s`로 공통 문턱을 먼저 검사하고, 회원이면서 쿠폰이 있으면 `0073: i32.lt_s`로 100,000원을 다시 검사합니다. 명령과 전체 모듈은 서로 달랐지만 두 결과 벡터의 80건은 모두 같았습니다. 예를 들어 쿠폰이 있는 100,000원 회원 주문의 최종액은 둘 다 85,000원이었습니다. [P01 실제 명령](evidence/wasm006/p01-wasm.txt) / [P02 실제 명령](evidence/wasm006/p02-wasm.txt)

## 승인된 코어 실행 및 시험 범위

정상 CLI는 `--backend wasm`에서 AIR 0.1의 타입과 보호 계약을 확인한 뒤 Wasmtime으로 바이너리를 검증합니다. 외부 import, WASI, 사용자 메모리, 테이블 또는 시작 함수가 없는 네 개 섹션의 프로파일입니다. checked 연산은 i64에서 계산한 뒤 i32 범위를 검사합니다. 해당 검사에서 발생한 트랩만 `overflow`로 전달합니다. bool은 공개 계약을 따라 i32 0/1로 왕복합니다. [WebAssembly 바이너리 사양](https://webassembly.github.io/spec/core/binary/instructions.html) / [Wasmtime .NET](https://github.com/bytecodealliance/wasmtime-dotnet/blob/main/docs/articles/intro.md)

런타임은 잠근 Wasmtime 50.0.1과 .NET 10.0.15입니다. Windows x64에서 WSL 2 Ubuntu Linux x64의 systemd와 bubblewrap으로 실행했습니다. Wasm 배치는 네트워크 네임스페이스, 실행 시간 8초, 메모리 256 MiB와 호출당 연료 1,000,000을 적용합니다. 게스트는 각 사례에 새 저장소를 만듭니다. AIR 0.2 외부 참조와 잘못된 오라클은 실패로 보고했고 게시 디렉터리를 만들지 않았습니다. [환경 및 패키지 SHA-256](evidence/wasm006/environment.json) / [음성 증거](evidence/wasm006/negative.json)

Release 단위·통합 테스트 39개가 통과했습니다. 기본 공개 CLI에서 기능 001 시드 10개와 확대 148개를 Wasmtime, 참조 실행기 및 실제 직접 CIL로 대조했습니다. 기능 003도 다시 실행해 기존 양성 결과 30개와 음성 사례 20건을 확인했습니다. 이 결과는 고정 환경에서의 측정이며 모든 AIR 표현이나 플랫폼에서의 의미 동치와 바이너리 합류성을 보장하지 않습니다. [기능 001 검증 결과](evidence/wasm006/regression.json)

## 재현 명령

기능 005 원본과 `artifacts/cil-repro-004-verified` 및 `artifacts/prompt-study-20261225`를 둔 프로젝트에서 실행합니다. 실험 스크립트는 해당 기록을 읽고 모델에 연결하지 않습니다. 표준 CLI의 기본 대조는 직접 CIL을 새로 실행합니다. 80건 재실험에서는 기존 CIL 사례 결과를 고정해 모델 후보마다 기대값과 비교했습니다.

```powershell
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
dotnet restore AIRSharp.sln --locked-mode
dotnet build AIRSharp.sln -c Release --no-restore
dotnet test AIRSharp.sln -c Release --no-build
$run = 'artifacts/wasm-replay-' + [guid]::NewGuid().ToString('N')
& ./.tooling/specify/Scripts/python.exe -B scripts/replay-wasm-study.py --output $run
```
