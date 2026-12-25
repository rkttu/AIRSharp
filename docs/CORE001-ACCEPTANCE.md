# AIRSharp 기능 001 인수 검증과 생성 비교

2026년 12월 25일, `001-air-core`에서 AIRSharp 초안 v0.2의 인수 코퍼스를 확장하고 C# 직접 생성과 AIR JSON 생성을 로컬에서 비교했습니다. 이 문서는 실행 증거와 기술적 판정을 기록합니다. 소유자 승인과 수용 결정은 별도 단계로 남겼습니다. [기능 001 명세](../specs/001-air-core/spec.md)

후보의 검증과 게시 차단, 세 실행 경로의 차분 결과, 동일 입력의 반복 빌드, 모델 생성 비교를 각각 측정했습니다. 코퍼스와 실험 조건을 결과 확인 전에 고정하고 빌드 및 실행에 사용할 기대 해시를 기록했습니다. [코퍼스 잠금](../tests/acceptance/corpus-lock.json), [실험 조건](../tests/acceptance/protocol.json)

## 인수 기준과 판정

기능 001의 SC-001부터 SC-005까지 적용했습니다. 아래 판정은 이 환경에서 확보한 기술적 증거를 뜻합니다. [계획](../specs/001-air-core/plan.md), [작업 목록](../specs/001-air-core/tasks.md)

| 기준 | 실행 결과 | 기술적 판정 |
| --- | --- | --- |
| SC-001 후보 검증 | 양성 22건 통과. 음성 35건은 모두 기대 진단으로 거부했고 신규 게시 0건 | 충족 |
| SC-002 독립 차분 | 고정 시드 100건과 경계 48건에서 참조 실행기, C#, CIL 불일치 0건 | 충족 |
| SC-003 정적 검사와 실패 폐쇄 | 양성 22건의 C# 및 CIL 산출물 44개가 API, 참조, 명령 및 ILVerify 검사에 통과. 승인 해시 불일치, ILVerify 부재, 격리 타임아웃 모두 신규 게시 0건 | 충족 |
| SC-004 재현 | 깨끗한 출력 경로 3곳에서 정규 IR과 생성 C# SHA-256 일치. 확장 모듈의 두 백엔드가 같은 계약 API와 차분 결과를 제공 | 충족 |
| SC-005 생성 비교 | 10개 대응 과제에 두 비교군 실행. 최초와 최종 통과율, 정책 위반 검출, 수정, 토큰, 소요 시간, 실패 원인 기록 | 예비 실험 조건 충족 |

## 독립 기대값과 실패 차단

제공된 양성 1건과 음성 5건에 각각 21건과 30건을 추가했습니다. 후보 문서와 코퍼스의 원시 SHA-256은 실행 전에 잠금 파일에 기록했습니다. 기대값은 별도 Python 정수 연산과 불리언 식으로 계산했습니다. signed i32 경계를 넘는 정수는 `overflow`로 분류했습니다. [코퍼스 작성 코드](../tests/acceptance/corpus.py), [원본 시드](../specs/001-air-core/fixtures/README.md)

차분 입력 148건에서 i32 반환 82건, bool 반환 43건, 오버플로 23건을 확인했습니다. 비가환 뺄셈, signed 비교, bool 동등 비교, 순방향 호출, 호출에서 전파된 오버플로와 선택하지 않은 분기의 지연 실행을 포함합니다. 격리 실행기 호출은 두 백엔드 합계 296건입니다. [차분 실행 원본 결과](evidence/core001/conformance.json)

타임아웃 시험은 임시 복제본의 제한 서비스 안에서 4초 지연을 삽입했습니다. 서비스 진입 표식과 지연 완료 표식을 대조한 결과 2초 제한으로 실행이 중단됐으며 CLI가 `AIR5002`를 반환했습니다. 검증기 미설치 시험에서는 별도 도구 저장소에서 `AIR4002`를 확인했습니다. [실패 모의 증거](evidence/core001/faults.json), [후보 검증 증거](evidence/core001/gates.json)

최종 Release 빌드는 경고와 오류 없이 완료했습니다. 단위 테스트 20건과 통합 테스트 12건을 통과했습니다. 통합 테스트에는 API와 명령 목록 검사를 통과하지만 i32 반환값을 스택에 올리지 않는 CIL에 대해 ILVerify가 `AIR4002`를 반환하는 경우를 추가했습니다. [회귀 테스트 요약](evidence/core001/regression.json)

## 생성 비교의 공통 조건

모델은 Qwen2.5-Coder-1.5B-Instruct GGUF Q4_K_M 한 종류를 사용했습니다. Windows의 llama.cpp b13664 CPU 실행기를 루프백에 띄워 두 비교군 모두 동일한 모델, 컨텍스트 4096, 생성 상한 640토큰, 온도 0, 시드 20261225와 최대 1회 수정을 적용했습니다. 과제와 비교군의 순서는 시드 20261226으로 섞었습니다. [모델 배포 페이지](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/tree/f86cb2c1fa58255f8052cc32aeede1b7482d4361), [실행기 배포 검증](https://github.com/ggml-org/llama.cpp/attestations/85892103)

각 비교군에 같은 계약과 같은 공개 사례 두 건을 주고, 동일한 고정 코퍼스 전체로 결과를 판정했습니다. 처음 공개한 두 건 외의 입력은 수정 시에도 공개하지 않았습니다. C#은 제한된 단일 순수 메서드를, AIR는 기준 JSON을 원시 응답 그대로 검사했습니다. C# 직접 생성과 AIR의 C# 백엔드 모두 같은 Roslyn, API 및 참조 검사, ILVerify와 격리 실행기를 거쳤습니다. CIL은 독립 차분 시험에서 대조했습니다. [비교 실행 코드](../tests/acceptance/study.py), [비교 평가기](../tests/AIRSharp.Experiment/Program.cs)

## 원시 응답의 통과율과 비용

최초 및 최종 통과는 각 과제의 문법, 정책, 빌드, 독립 기대값을 모두 검사한 결과입니다. 별도의 정책 위반 시험에는 내보내기 이름 변경, 매개변수 타입 변경, 외부 호출과 검사 산술 누락을 각 비교군에 한 건씩 주입했습니다. [응답과 판정 원본](evidence/core001/study-results.json)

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

## 실행 환경과 재현

호스트는 Windows 11 Pro x64, Intel Core i7-1185G7 4코어 8스레드, 메모리 약 32 GiB였습니다. .NET SDK 10.0.405와 ILVerify 10.0.16을 사용했습니다. 실행 어셈블리는 WSL 2 Ubuntu의 Linux x64 .NET 10.0.15에서 bubblewrap 0.11.1과 systemd 259의 제한 서비스로 실행했습니다. 서비스마다 메모리 256 MiB, 스왑 0, 태스크 32개, 시간 2초, 네트워크 네임스페이스와 UID 65534를 적용했습니다. [격리 실행 스크립트](../scripts/run-isolated.sh)

PowerShell 7에서 새 출력 경로를 지정해 인수 검증과 비교 실험을 다시 실행할 수 있습니다. 다운로드 스크립트는 모델과 실행기의 고정 해시를 확인합니다. 최초 의존성 복원과 공개 모델 및 실행기 다운로드 이후 생성 요청은 로컬에서 처리합니다.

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
$modelRuntime = & .\tests\acceptance\Get-LocalStudyRuntime.ps1
& $python tests/acceptance/study.py --output "artifacts/paired-$run" --model $modelRuntime.Model --server $modelRuntime.Server --runtime-lock tests/acceptance/runtime-lock.json
& $python tests/acceptance/diagnose_fences.py --study "artifacts/paired-$run/study-results.json" --output "artifacts/fences-$run"
& $python tests/acceptance/audit_evidence.py
```

## 남은 승인과 검증 범위

여기까지 정리하면 기능 001의 인수 코퍼스와 예비 비교를 재현할 수 있는 로컬 증거를 확보했습니다. 코퍼스의 기대값, 정책 적용 방식, T031 수용 여부는 소유자가 별도로 결정합니다. 운영에서 승인 저장소의 권한 분리와 CI의 읽기 전용 전달도 별도 검증 범위에 남습니다. [헌법](../.specify/memory/constitution.md), [인수 체크리스트](../specs/001-air-core/checklists/requirements.md)

macOS arm64 실행 환경은 제공되지 않았습니다. WSL Ubuntu에서 사용할 수 있는 SDK 10.0.115는 프로젝트의 고정 SDK 10.0.405와 달라 Linux에서의 전체 빌드 및 CI는 이번에 실행하지 않았습니다. 비교 실험은 로컬 모델 한 종류로 진행했고 기능 002의 형식 및 패치 비교는 후속 범위로 남겼습니다. [기능 002 실험 계획](../specs/002-air-agent-representations/experiment.md)
