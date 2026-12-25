# AIRSharp 기능 001 인수 검증

2026년 12월 25일, `001-air-core`에 AIRSharp 초안 v0.2의 비모델 인수 범위인 SC-001~SC-004를 기록했습니다. 사용자의 범위 결정에 따라 로컬 모델 기반 생성 비교를 현행 인수 판정과 기본 검증 절차에서 제외했습니다. 개발 검증의 기술적 판정과 소유자의 정식 수용 결정을 구분합니다. [기능 001 명세](../specs/001-air-core/spec.md)

현행 검증에서는 후보의 검증과 게시 차단, 세 실행 경로의 차분 결과, 동일 입력의 반복 빌드를 확인합니다. 코퍼스와 빌드 및 실행에 사용할 기대 해시를 사전에 고정했습니다. [코퍼스 잠금](../tests/acceptance/corpus-lock.json)

## 현행 인수 기준과 작업 상태

아래 판정은 이 환경에서 확보한 기술적 증거를 기준으로 합니다. 원본 명세의 기준과 작업 목록은 기존 내용을 유지합니다. [계획](../specs/001-air-core/plan.md), [작업 목록](../specs/001-air-core/tasks.md)

| 기준 | 실행 결과 | 기술적 판정 |
| --- | --- | --- |
| SC-001 후보 검증 | 양성 22건 통과. 음성 35건은 모두 기대 진단으로 거부했고 신규 게시 0건 | 충족 |
| SC-002 독립 차분 | 고정 시드 100건과 경계 48건에서 참조 실행기, C#, CIL 불일치 0건 | 충족 |
| SC-003 정적 검사와 실패 폐쇄 | 양성 22건의 C# 및 CIL 산출물 44개가 API, 참조, 명령 및 ILVerify 검사에 통과. 승인 해시 불일치, ILVerify 부재, 격리 타임아웃 모두 신규 게시 0건 | 충족 |
| SC-004 재현 | 깨끗한 출력 경로 3곳에서 정규 IR과 생성 C# SHA-256 일치. 확장 모듈의 두 백엔드가 같은 계약 API와 차분 결과를 제공 | 충족 |
| SC-005 / T030 / G5 생성 비교 | 원본은 C# 및 AIR JSON 후보를 생성하는 예비 실험을 규정. 기존 로컬 모델 결과는 보관 | 현 단계 제외 및 보류 |
| T031 / G6 수용 결정 | 원본 인수 체크리스트와 Companion의 승인 대기 상태를 유지 | 소유자 승인 대기 |

원본 명세가 별도로 요구하는 비모델 비교는 동일 IR의 참조 실행기, C# 백엔드, CIL 백엔드 사이의 동작 차분과 반복 빌드 재현입니다. SC-002/T024의 148건 차분과 SC-004/T026의 3회 반복으로 두 기준을 충족했습니다. SC-005/T030은 생성 후보를 다루는 별도 실험으로, 차분이나 재현 결과를 근거로 완료 처리하지 않습니다. [기능 001 성공 기준](../specs/001-air-core/spec.md), [반복 빌드 증거](evidence/core001/repro.json)

## 독립 기대값과 실패 차단

제공된 양성 1건과 음성 5건에 각각 21건과 30건을 추가했습니다. 후보 문서와 코퍼스의 원시 SHA-256은 실행 전에 잠금 파일에 기록했습니다. 기대값은 별도 Python 정수 연산과 불리언 식으로 계산했습니다. signed i32 경계를 넘는 정수는 `overflow`로 분류했습니다. [코퍼스 작성 코드](../tests/acceptance/corpus.py), [원본 시드](../specs/001-air-core/fixtures/README.md)

차분 입력 148건에서 i32 반환 82건, bool 반환 43건, 오버플로 23건을 확인했습니다. 비가환 뺄셈, signed 비교, bool 동등 비교, 순방향 호출, 호출에서 전파된 오버플로와 선택하지 않은 분기의 지연 실행을 포함합니다. 격리 실행기 호출은 두 백엔드 합계 296건입니다. [차분 실행 원본 결과](evidence/core001/conformance.json)

타임아웃 시험은 임시 복제본의 제한 서비스 안에서 4초 지연을 삽입했습니다. 서비스 진입 표식과 지연 완료 표식을 대조한 결과 2초 제한으로 실행이 중단됐으며 CLI가 `AIR5002`를 반환했습니다. 검증기 미설치 시험에서는 별도 도구 저장소에서 `AIR4002`를 확인했습니다. [실패 모의 증거](evidence/core001/faults.json), [후보 검증 증거](evidence/core001/gates.json)

범위 조정 후 Release 빌드는 경고와 오류 없이 완료했고 단위 테스트 20건과 통합 테스트 12건이 통과했습니다. 기본 인수 검증의 후보 검사, 차분, 반복 빌드, 결함 주입을 다시 실행했습니다. 새 차분 결과와 반복 빌드 기록의 SHA-256은 각각 보관본과 일치했습니다. 통합 테스트에는 API와 명령 목록 검사를 통과하지만 i32 반환값을 스택에 올리지 않는 CIL에 대해 ILVerify가 `AIR4002`를 반환하는 경우를 포함합니다. [회귀 테스트 요약](evidence/core001/regression.json)

## 보관한 로컬 모델 비교

과거 실행은 Qwen2.5-Coder-1.5B-Instruct GGUF의 Q4_K_M 양자화 모델을 사용했습니다. Windows에서 llama.cpp b13664를 CPU 전용으로 실행하고 `127.0.0.1`의 채팅 완성 API로 후보를 생성했습니다. 두 비교군에 컨텍스트 4096, 생성 상한 640토큰, 온도 0, 시드 20261225와 최대 1회 수정을 적용했습니다. 과제와 비교군의 순서는 시드 20261226으로 섞었습니다. [실험 조건](../tests/acceptance/protocol.json), [실행기 잠금](../tests/acceptance/runtime-lock.json), [응답 및 판정 원본](evidence/core001/study-results.json)

각 비교군에 같은 계약과 같은 공개 사례 두 건을 주고, 동일한 고정 코퍼스 전체로 결과를 판정했습니다. 처음 공개한 두 건 외의 입력은 수정 시에도 공개하지 않았습니다. C#은 제한된 단일 순수 메서드를, AIR는 기준 JSON을 원시 응답 그대로 검사했습니다. C# 직접 생성과 AIR의 C# 백엔드 모두 같은 Roslyn, API 및 참조 검사, ILVerify와 격리 실행기를 거쳤습니다. CIL은 독립 차분 시험에서 대조했습니다. [비교 실행 코드](../tests/acceptance/study.py), [비교 평가기](../tests/AIRSharp.Experiment/Program.cs)

## 과거 모델 응답의 통과율과 비용

7/10과 0/10은 같은 모델이 만든 C# 메서드와 AIR JSON 후보가 각각 문법, 정책, 빌드 및 독립 기대값 검사를 모두 통과한 과제 수를 뜻합니다. 백엔드 차분 결과는 위의 SC-002에서 별도로 판정합니다. 정책 위반 시험에는 내보내기 이름 변경, 매개변수 타입 변경, 외부 호출과 검사 산술 누락을 각 비교군에 한 건씩 주입했습니다. [응답과 판정 원본](evidence/core001/study-results.json)

| 측정 항목 | C# 직접 생성 | AIR 기준 JSON |
| --- | ---: | ---: |
| 최초 통과 | 7/10 | 0/10 |
| 최대 1회 수정 후 통과 | 7/10 | 0/10 |
| 정책 위반 검출 | 4/4 | 4/4 |
| 수정 요청 | 3 | 10 |
| 모델 호출 | 13 | 20 |
| 입력 토큰 | 4,825 | 10,971 |
| 출력 토큰 | 328 | 2,810 |
| 누적 토큰 | 5,153 | 13,781 |
| 과제별 누적 토큰 중앙값 | 359 | 1,399.5 |
| 모델 응답 누적 시간 | 39.672초 | 169.423초 |
| 평가기 누적 시간 | 59.893초 | 2.840초 |

최종 응답 중 C# 3건과 AIR 10건 모두 마크다운 코드 블록으로 시작했습니다. C# 3건은 `CS1001`, AIR 10건은 `AIR1001`에서 멈췄습니다. 이 결과는 raw 출력 형식까지 포함한 이번 모델의 성공률을 보여 줍니다. AIR 응답은 문법 검사에서 종료했으므로 평가기 시간은 실제 격리 실행량의 차이를 반영합니다. 토큰은 로컬 서버의 응답 사용량을 합산했으며, 시간은 단일 세션에서 측정했습니다. 모델과 양자화 버전 각 한 종류, 과제 10건의 실험이므로 이 수치로 표현 방식의 일반적인 우위를 판정할 수 없습니다. [실행별 사용량과 진단](evidence/core001/study-results.json)

원시 응답 평가를 마친 뒤 단일 코드 블록으로만 감싼 최종 응답 13건에서 바깥 구분자를 제거해 별도로 재검사했습니다. C# 3건 중 2건은 통과했고 1건은 단일 반환식 제약을 위반했습니다. AIR 10건은 모두 필수 속성 `functions[0].failures`가 누락되어 거부했습니다. 본 실험 점수와 토큰 집계는 원시 응답 판정을 기준으로 유지했습니다. [코드 블록 제거 진단](evidence/core001/fence-replay.json)

보관 증거를 점검할 때에는 `audit_evidence.py --include-historical-study`로 원시 응답의 해시와 집계만 확인할 수 있습니다. 이 옵션도 추론을 실행하지 않습니다. [증거 감사 코드](../tests/acceptance/audit_evidence.py)

## 모델 추론을 포함하지 않는 기본 검증

호스트는 Windows 11 Pro x64, Intel Core i7-1185G7 4코어 8스레드, 메모리 약 32 GiB였습니다. .NET SDK 10.0.405와 ILVerify 10.0.16을 사용했습니다. 실행 어셈블리는 WSL 2 Ubuntu의 Linux x64 .NET 10.0.15에서 bubblewrap 0.11.1과 systemd 259의 제한 서비스로 실행했습니다. 서비스마다 메모리 256 MiB, 스왑 0, 태스크 32개, 시간 2초, 네트워크 네임스페이스와 UID 65534를 적용했습니다. [격리 실행 스크립트](../scripts/run-isolated.sh)

PowerShell 7에서 새 출력 경로를 지정해 기본 인수 검증을 실행합니다. `acceptance.py --phase all`은 후보 검증, 백엔드 차분, 반복 빌드와 결함 주입을 실행합니다. 기본 증거 감사는 저장된 비모델 결과를 대조합니다.

```powershell
Set-Location 'D:\Projects\AIRSharp'
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$env:PYTHONDONTWRITEBYTECODE = '1'
dotnet tool restore --configfile NuGet.Config
dotnet restore AIRSharp.sln --locked-mode
dotnet build AIRSharp.sln -c Release --no-restore
dotnet test AIRSharp.sln -c Release --no-build
$python = '.\.tooling\specify\Scripts\python.exe'
$run = [guid]::NewGuid().ToString('N')
& $python tests/acceptance/acceptance.py --phase all --output "artifacts/acceptance-$run"
& $python tests/acceptance/audit_evidence.py
```

## 남은 승인과 검증 범위

여기까지 정리하면 기능 001의 현행 인수 증거는 결정론적 후보 검증과 두 백엔드의 차분 및 재현 결과로 구성합니다. 코퍼스의 기대값, 정책 적용 방식, T031 수용 여부는 소유자가 별도로 결정합니다. 운영에서 승인 저장소의 권한 분리와 CI의 읽기 전용 전달도 별도 검증 범위에 남습니다. [헌법](../.specify/memory/constitution.md), [인수 체크리스트](../specs/001-air-core/checklists/requirements.md)

macOS arm64 실행 환경은 제공되지 않았습니다. WSL Ubuntu에서 사용할 수 있는 SDK 10.0.115는 프로젝트의 고정 SDK 10.0.405와 달라 Linux에서의 전체 빌드 및 CI는 실행하지 않았습니다. 로컬 모델 비교는 현 단계에서 보류했습니다. 기능 002의 형식 및 패치 비교는 별도 기능 범위에 남아 있습니다. [기능 002 실험 계획](../specs/002-air-agent-representations/experiment.md)
