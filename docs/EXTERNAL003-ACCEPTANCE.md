# AIRSharp 기능 003 외부 참조 인수 기록

기능 003은 AIR 0.2 후보에서 승인한 관리형 정적 메서드를 호출합니다. Windows x64에서 로컬 NuGet `Company.Billing.Fees 1.2.3` 및 전이 패키지 `Company.Billing.Rates 2.1.0`을 만들고, 같은 어셈블리 바이트를 직접 DLL 공급 방식에도 사용했습니다. [기능 명세](../specs/003-air-external-references/spec.md) / [CLI 계약](../specs/003-air-external-references/contracts/cli.md)

## 수수료 경계와 실제 외부 호출

| 공급 방식 | 입력 | 기대값 | 참조 실행기 | 생성 C# | 직접 CIL |
| --- | ---: | ---: | ---: | ---: | ---: |
| 로컬 DLL | 49,999 | 51,499 | 51,499 | 51,499 | 51,499 |
| 로컬 DLL | 50,000 | 50,000 | 50,000 | 50,000 | 50,000 |
| 로컬 NuGet | 49,999 | 51,499 | 51,499 | 51,499 | 51,499 |
| 로컬 NuGet | 50,000 | 50,000 | 50,000 | 50,000 | 50,000 |

수수료 경계 결과 12개와 bool 결과 12개 및 승인한 오버플로 결과 6개가 일치했습니다. 두 공급 방식에서 두 백엔드의 메타데이터 검사와 ILVerify가 통과했습니다. 영수증은 `Total → Company.Billing.Fees.FeePolicy.Apply(i32) → i32` 호출 토큰을 기록합니다. 수수료가 부과되는 입력에서 세 실행 경로는 같은 SHA-256의 `Company.Billing.Rates.dll`을 실제로 로드했습니다. [AIR 후보](../specs/003-air-external-references/fixtures/fee.air.json) / [독립 기대값](../specs/003-air-external-references/fixtures/fee.cases.json) / [실행 증거](evidence/external003/)

## 거부 기준과 기존 기능 회귀

공개 CLI에서 음성 사례 20건을 실행했습니다. 동일 식별자의 변조 DLL, PE 식별자 불일치, 패키지 및 잠금 해시 변경, 전이 DLL 및 패키지 누락과 충돌, 미승인 별칭과 오버로드, 승인 계약에 없는 실패, 효과 선언과 실제 환경 API 호출, 기대값 불일치, 격리 불가, systemd 제한 시간 초과 및 0.1 CLI의 0.2 후보 거부를 확인했습니다. 외부 호출 대조에 실패한 경우 새 배포 디렉터리를 만들지 않았습니다. [음성 영수증](evidence/external003/negative.json)

기존 단위 테스트 20개와 통합 테스트 12개를 통과했습니다. 기능 001의 비모델 검증에서 102개 게이트, 148개 차분 사례, 3회 반복 빌드와 결함 주입 2건이 통과했습니다. 원본 ZIP의 파일 56개는 모두 바이트 단위로 일치했습니다. [기능 001 현행 인수 기준](CORE001-ACCEPTANCE.md) / [기능 001 재검증 요약](evidence/external003/core001-regression.json)

## 로컬 재현

PowerShell 7에서 다음 명령을 실행하면 별도의 산출물 디렉터리에 로컬 피드, 잠금 파일, DLL, 승인 입력 및 세 경로의 실행 증거를 생성합니다. 테스트는 자체 fixture에 한해 그 실행에서 만든 파일의 승인 해시를 계산합니다. 운영에서는 후보와 분리된 승인자가 기대 해시를 제공합니다.

```powershell
Set-Location D:/Projects/AIRSharp
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
dotnet tool restore --configfile NuGet.Config
dotnet restore AIRSharp.sln --locked-mode
dotnet build AIRSharp.sln -c Release --no-restore
dotnet test AIRSharp.sln -c Release --no-build --no-restore
./scripts/test-external-references.ps1 -IncludeRejections
```

검증 환경은 Windows 10.0.26300 x64, PowerShell 7.6.11, SDK 10.0.405, ILVerify 10.0.16, WSL 2 Ubuntu 26.04.1 x86_64 및 Linux .NET 런타임 10.0.15입니다. systemd 259와 bubblewrap 0.11.1을 사용했습니다. 각 격리 실행의 제한은 메모리 256 MiB, 스왑 0, 태스크 32개, 시간 2초입니다. [격리 스크립트](../scripts/run-isolated.sh)

## 지원 범위

첫 프로파일은 `net10.0/linux-x64`와 컴파일 및 실행에 동일한 관리형 바이너리를 사용하는 로컬 피드를 지원합니다. 순수 정수와 불리언 연산의 닫힌 IL 범위를 사용합니다. 별도 참조 어셈블리, RID별 대체 자산, 네이티브 코드, 상태 보유 라이브러리 및 네트워크를 통한 직접 패키지 복원은 지원 범위 밖입니다. macOS와 WSL을 사용하지 않는 Windows는 실행 검증 범위에 포함하지 않았습니다. 운영 승인 저장소의 권한 분리와 독립 보안 검토는 별도 확인 범위입니다. [데이터 모델](../specs/003-air-external-references/data-model.md)
