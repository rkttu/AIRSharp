# AIRSharp 코어 프로토타입

2026년 12월 25일에 AIRSharp Spec Kit 초안 v0.2를 `D:\Projects\AIRSharp`의 독립 Git 저장소에 가져왔습니다. 기능 001의 .NET 10 CLI를 구현했습니다. 첨부 ZIP의 SHA-256은 `b44b17d73dc843a87f5a7011011bb39407f686ca2eecc25a9d0a2b70375c8743`이며, 원본 56개 파일은 ZIP의 바이트와 일치합니다.

프로토타입은 후보 검증, C# 및 CIL 생성, 함수 단위 변경 비교와 독립 기대값 대조를 제공합니다. 아래 절차는 최초 시드로 프로토타입을 실행하는 방법입니다. 확대 코퍼스와 현행 인수 범위는 별도 보고서에서 확인할 수 있습니다. [기능 001 인수 검증](CORE001-ACCEPTANCE.md)

## 기능 001의 명세와 작업 범위

원본의 [명세](../specs/001-air-core/spec.md), [계획](../specs/001-air-core/plan.md), [작업 목록](../specs/001-air-core/tasks.md)을 기준으로 삼았습니다. 사용자의 요청에 따라 첫 로컬 구현을 진행했습니다. [헌법](../.specify/memory/constitution.md)의 정식 승인 상태와 원본 [인수 체크리스트](../specs/001-air-core/checklists/requirements.md)는 초안 상태를 유지합니다.

| 작업 범위 | 프로토타입 결과 |
| --- | --- |
| T002, T005~T014 | .NET 10 SDK 고정, 닫힌 IR 모델, 엄격한 UTF-8 JSON, 원시 및 정규 해시, 타입과 재귀 검사, 계약 기대 해시 검증 |
| T016~T021, T023~T024 | 참조 실행기, 두 백엔드, 정적 API 및 참조 검사, ILVerify, 격리 실행과 제공 시드 대조 |
| T022, T025~T027 | 잘못된 입력과 기존 출력 거부, 함수 ID별 변경 비교, 반복 생성 해시, 실행 미확인 시 종료 상태 검사 |
| T004, T015, T024, T026 | 후속 검증에서 확대 코퍼스, 두 백엔드의 차분 및 반복 빌드 증거 확보. 코퍼스 정식 승인 대기 |
| T030 | 로컬 모델 생성 비교를 현행 인수와 기본 검증 범위에서 제외하고 과거 기록으로 보관 |
| T001, T003, T028, T031 | 정식 승인, 운영 정책 분리, 교차 플랫폼 전체 CI와 최종 수용 검토 대기 |

## 프로젝트 범위의 Spec Kit와 Companion

GitHub Spec Kit 1.5.1은 태그가 가리키는 커밋 `76b80b5f439b7413978c2b28c752a09f92918b3e`에서 설치했습니다. 프로젝트 내 Python 환경은 `.tooling/specify`에 두었습니다. Codex 스킬 9개는 `.agents/skills`에 있고, 기능 선택과 템플릿은 `.specify`에서 관리합니다. [GitHub Spec Kit 1.5.1](https://github.com/github/spec-kit/releases/tag/v1.5.1)

SpecKit Companion 0.31.0은 게시자가 배포한 ZIP의 SHA-256 `a061fa1de3f7daeb38ef54ca7b7f9c4dcf4e40ff10afc4dfe49f31ea798af0c5`를 대조한 뒤 로컬 디렉터리에서 설치했습니다. 설치 파일 56개를 배포 ZIP과 대조했습니다. Companion 명령 23개를 Codex 스킬로 등록하고 Companion 워크플로도 등록했습니다. [SpecKit Companion 0.31.0](https://github.com/alfredoperez/speckit-companion/releases/tag/speckit-ext-v0.31.0)

PowerShell 7에서 설치 상태와 기능 선택을 다시 확인할 수 있습니다. Companion Doctor는 실행 이력이 없는 초안의 기록 검사 항목을 건너뜁니다.

```powershell
Set-Location 'D:\Projects\AIRSharp'
$specify = '.\.tooling\specify\Scripts\specify.exe'
& $specify integration status
& $specify extension list
& $specify workflow list
& $specify artifact info command:speckit.companion.doctor --json
& .\.specify\scripts\powershell\check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks
& .\.tooling\specify\Scripts\python.exe .\.specify\extensions\companion\scripts\doctor.py --feature-dir specs/001-air-core
```

## Windows에서 빌드와 테스트

`global.json`은 .NET SDK 10.0.405를 고정합니다. 로컬 도구 매니페스트는 ILVerify 10.0.16을 고정합니다. 다음 명령은 SDK 및 NuGet 작업 경로를 프로젝트 내부로 지정합니다.

```powershell
Set-Location 'D:\Projects\AIRSharp'
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$env:NUGET_HTTP_CACHE_PATH = Join-Path $PWD '.tooling/nuget/http'
dotnet tool restore --configfile NuGet.Config
dotnet restore AIRSharp.sln --locked-mode
dotnet build AIRSharp.sln -c Release --no-restore
dotnet test AIRSharp.sln -c Release --no-build
```

## 시드 후보의 검증과 두 백엔드 생성

다음 해시는 첨부에 포함된 개발용 계약을 가리킵니다. 별도 후보를 검사할 때는 승인자가 제공한 기대 해시를 전달합니다. `--out`에 지정하는 빌드 디렉터리는 매번 새 이름을 사용합니다. [CLI 계약](../specs/001-air-core/contracts/cli.md)

```powershell
$air = '.\src\AIRSharp.Cli\bin\Release\net10.0\air.exe'
$fixtures = '.\specs\001-air-core\fixtures'
$contract = "$fixtures/sample.contract.json"
$approved = 'b4bc51495997a232ec2c2662b39d6c582fbe77303d5c85ac9f9084781155aa31'
$run = "artifacts/demo-$([guid]::NewGuid().ToString('N'))"
& $air validate "$fixtures/sample.air.json" --contract $contract --approved-sha256 $approved --json
& $air validate "$fixtures/invalid-type.air.json" --contract $contract --approved-sha256 $approved --json
& $air build "$fixtures/sample.air.json" --contract $contract --approved-sha256 $approved --backend csharp --out "$run/csharp" --json
& $air build "$fixtures/sample.air.json" --contract $contract --approved-sha256 $approved --backend cil --out "$run/cil" --json
& $air compare --before "$fixtures/sample.air.json" --after "$fixtures/sample.air.json" --json
```

타입 오류의 기대 종료 코드는 2이며 진단 코드는 `AIR2001`입니다. 두 빌드의 `receipt.json`에는 정적 검사와 ILVerify 결과가 기록됩니다. 변경 비교는 함수 ID별 추가, 삭제, 서명, 본문 및 실패 선언의 변화를 표시합니다.

## WSL Ubuntu에서 격리 대조 실행

Windows에서 `AIRSHARP_ISOLATION=wsl-ubuntu`를 지정하면 프로젝트의 실행기가 WSL 2 Ubuntu의 Linux x64 .NET 런타임 10.0.15를 사용합니다. 검증한 환경에는 동작하는 systemd 사용자 서비스와 cgroup v2, bubblewrap이 있습니다. 실행기는 각 호출에 메모리 256 MiB, 스왑 0, 태스크 32개, 2초 한도의 임시 서비스를 사용합니다. 각 샌드박스는 별도의 네트워크 네임스페이스와 UID 65534를 사용합니다. 대조에 성공하면 CLI가 결과를 새 디렉터리에 기록합니다. [명세의 실행 의미와 제한](../specs/001-air-core/data-model.md)

```powershell
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
$casesHash = '6e1105843d4d48d553539f812b0f45335f1a68256527b51f3196eed358dae48b'
& $air conformance "$fixtures/sample.air.json" --contract $contract --approved-sha256 $approved --cases "$fixtures/sample.cases.json" --approved-cases-sha256 $casesHash --out "$run/conformance" --json
```

성공하면 `conformance.json`에 각 사례의 기대값, 참조 실행기 결과, C# 결과, CIL 결과를 기록합니다. 환경 선택이나 격리 검사에 실패하면 종료 코드 5와 `AIR5002`를 반환하고 대조 결과 디렉터리를 만들지 않습니다.

## 검증 증거와 남은 수용 조건

Windows x64에서 Release 빌드는 경고와 오류 없이 완료했고, 단위 테스트 20개와 CLI 통합 테스트 11개가 통과했습니다. 제공된 무효 후보 5개를 기대한 진단 코드로 거부했습니다. C#을 세 번 빌드한 결과 정규 IR과 생성 소스의 SHA-256이 일치했습니다. [시드 입력과 기대 결과](../specs/001-air-core/fixtures/README.md)

WSL 2 Ubuntu에서 제공된 시드 10건을 참조 실행기와 두 백엔드에서 대조했습니다. 정상 반환, 양방향 오버플로, 내부 호출, 지연 분기와 부호 있는 비교에서 불일치는 0건이었습니다. 로컬 증거는 `artifacts/conformance-verified/conformance.json`과 같은 디렉터리의 백엔드별 `receipt.json`에 있습니다. [시드 코퍼스](../specs/001-air-core/fixtures/sample.cases.json)

여기까지 정리하면 기능 001의 실행 가능한 로컬 프로토타입과 확대 인수 증거를 제공합니다. 확대 검증에서 양성 22건, 음성 35건, 차분 148건과 ILVerify 부재 및 타임아웃을 확인했습니다. 정식 수용과 macOS arm64 및 기본 Linux x64의 전체 CI는 후속 범위입니다. [인수 기준과 검증 결과](CORE001-ACCEPTANCE.md#현행-인수-기준과-작업-상태)

[기능 002](../specs/002-air-agent-representations/spec.md)의 추가 코덱, 의미 패치, 형식 비교 실험은 코어 이후 범위로 남겼습니다. 운영 환경에 적용할 때는 계약과 코퍼스 기대 해시를 전달하는 경로의 권한 분리를 별도로 검증할 수 있습니다.
