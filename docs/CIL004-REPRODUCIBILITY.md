# AIRSharp 기능 004 직접 CIL 재현성 검증

2026년 12월 25일 기존 수수료 실험의 AIR 40건을 Windows x64와 .NET SDK 10.0.405에서 다시 빌드하고 WSL 2 Ubuntu의 격리 실행기로 대조했습니다. 재추론을 실행하지 않았으며, 원본과 이전 증거 파일 771개의 경로 및 SHA-256이 실행 전후 동일했습니다. 원본 AIR 및 AIRSharp 정규 해시도 입력별로 일치했습니다. 새 직접 CIL DLL 40개는 같은 메서드 바이트, MVID와 전체 DLL 바이트를 생성했습니다. [명세](../specs/004-cil-reproducibility/spec.md) / [입력 잠금](../specs/004-cil-reproducibility/corpus-lock.json) / [집계](evidence/cil004/replay-summary.json)

## 부호 비교와 분기 의미

`a < b`와 `b <= a`의 상보 관계를 직접 CIL의 조건문에서 정규화합니다. 두 피연산자가 인자 읽기나 상수인 경우 역순의 signed `clt`와 교환한 분기로 내립니다. 복합식은 왼쪽부터 평가하고 signed `cgt`로 상보 조건을 검사합니다. 내부 및 외부 호출, checked 산술 결과와 오버플로 순서, 선택 분기의 지연 평가를 보존합니다. 조건문 밖의 비교와 AIR 및 승인 계약, 검증 절차는 기존 의미를 유지합니다. [조건문 생성기](../src/AIRSharp.Backend.Cil/CilBackend.cs) / [복합식과 실패 검증](evidence/cil004/guard-conformance.json)

## 최종 PE 콘텐츠의 식별자

직접 CIL 생성기는 명령과 메타데이터를 .NET 공개 인코더로 구성합니다. 파일 기록 전에 GUID 슬롯과 COFF 스탬프가 비어 있는 직렬화 스트림의 SHA-256으로 콘텐츠 ID를 계산합니다. PE 빌더는 그 ID의 스탬프를 쓰고, 생성기는 예약 슬롯에 ID의 GUID를 기록합니다. 검증은 완성한 DLL의 모든 바이트를 비교합니다. 바디나 공개 메타데이터가 달라지면 MVID가 달라짐을 테스트로 확인했습니다. [PE 생성 코드](../src/AIRSharp.Backend.Cil/CilImage.cs) / [.NET의 PE 직렬화](https://github.com/dotnet/runtime/blob/v10.0.16/src/libraries/System.Reflection.Metadata/src/System/Reflection/PortableExecutable/PEBuilder.cs#L82-L111) / [Roslyn 콘텐츠 기반 MVID](https://source.dot.net/Microsoft.CodeAnalysis/PEWriter/PeWriter.cs.html)

## 40개 입력과 20회 빌드 대조군

각 셀은 고유 개수와 같은 값을 가진 쌍의 비율을 나타냅니다. 각 20개 군은 190쌍, 40개 전체는 780쌍, 군 간 교차 비교는 400쌍을 계산했습니다.

| 표본 | 메서드 IL 전 → 후 | MVID 전 → 후 | 전체 DLL 전 → 후 |
| --- | --- | --- | --- |
| 동일 문장 20건 | 2종, 154/190 (81.05%) → 1종, 190/190 | 20종, 0/190 → 1종, 190/190 | 20종, 0/190 → 1종, 190/190 |
| 동치 문장 20건 | 2종, 171/190 (90.00%) → 1종, 190/190 | 20종, 0/190 → 1종, 190/190 | 20종, 0/190 → 1종, 190/190 |
| 전체 40건 | 2종, 669/780 (85.77%) → 1종, 780/780 | 40종, 0/780 → 1종, 780/780 | 40종, 0/780 → 1종, 780/780 |
| 두 군 사이 | 2종, 344/400 (86.00%) → 1종, 400/400 | 40종, 0/400 → 1종, 400/400 | 40종, 0/400 → 1종, 400/400 |
| 동일 AIR 대조군 20회 | 1종, 190/190 → 1종, 190/190 | 20종, 0/190 → 1종, 190/190 | 20종, 0/190 → 1종, 190/190 |

R01의 변경 전 36바이트는 `clt`와 `brfalse IL_001f`를 사용했습니다. R15의 변경 전 39바이트는 비교 피연산자 순서가 반대였고 `cgt; ldc.i4.0; ceq` 및 `brfalse IL_001c`로 가산 분기를 선택했습니다. 재빌드한 R01과 R15의 명령 바이트는 모두 기존 R01과 같습니다. `add.ovf`는 양쪽 모두 `IL_0019`에서 실행합니다. [R01 변경 전](evidence/cil004/r01-before.txt) / [R15 변경 전](evidence/cil004/r15-before.txt) / [R01 변경 후](evidence/cil004/r01-after.txt) / [R15 변경 후](evidence/cil004/r15-after.txt)

대표 재빌드의 MVID는 `fe789547-2a93-471e-a989-4da9ccf43fa8`이고 전체 DLL SHA-256은 `a26d78b3b15231fd4e4f961572b9d52da3baec81c75eb954a378ee686d64ffa5`입니다. 49,999원 → 51,499원, 50,000원 → 50,000원을 포함한 경계값 320/320개가 이전 기대값과 일치했습니다. 동일 AIR 대조군의 대표 DLL에서도 경계값 8개를 확인했습니다. [PE 바이트 및 반복 빌드 증거](evidence/cil004/replay-summary.json)

## 이전 기능 001의 해시와 회귀 검증

기능 001의 SC-004는 세 번 생성한 정규 IR과 생성 C# **소스** 해시를 비교했습니다. 보관된 `repro.json`은 `ir`과 `source`만 기록합니다. 기능 001 보고서가 일치한다고 기록한 다른 SHA-256은 차분 결과 및 반복 빌드 기록 파일의 해시입니다. 이번에는 직접 CIL의 메서드 IL에서 최종 DLL 바이트까지 별도로 비교했습니다. [기능 001 명세](../specs/001-air-core/spec.md) / [이전 반복 빌드 증거](evidence/core001/repro.json) / [기능 001 보고서](CORE001-ACCEPTANCE.md)

다중 메서드 빌드에서 스트림 인코더를 생성할 때마다 4바이트 정렬을 요구해 기능 003의 첫 실행이 중단됐습니다. 이미지가 하나의 메서드 본문 스트림 인코더를 공유하도록 수정한 뒤 양성 결과 30개와 음성 20건을 다시 통과했습니다. 두 공급 방식의 직접 CIL DLL 바이트도 일치합니다. 새 통합 테스트 4건과 기존 테스트를 포함한 36건이 통과했습니다. 별도의 signed 비교, 복합식, 오버플로와 미선택 분기 코퍼스 8건은 참조 실행기, C# 및 CIL의 결과가 모두 일치했습니다. [새 통합 테스트](../tests/AIRSharp.IntegrationTests/CilReproducibilityTests.cs) / [기능 003 실행 요약](evidence/cil004/external-regression.json)

기능 001의 검증 게이트 102개와 격리 차분 148건, 반복 생성 3회 및 결함 주입 2건이 통과했습니다. 다시 생성한 정규 IR 및 C# 소스의 SHA-256은 이전 3회 반복 생성 기록과 동일합니다. 환경 기록은 빌드를 시작했을 때의 Git 기준 커밋과 실제로 실행한 CLI 및 변경된 CIL 백엔드의 SHA-256을 함께 보관합니다. [기능 001 재검증 요약](evidence/cil004/core-regression.json)

## 재현 조건과 한계

기존 `artifacts/prompt-study-20261225` 및 기존 수수료 데모를 둔 저장소 루트에서 다음을 실행합니다. 재실행기는 승인한 이전 스크립트와 입력의 해시를 확인하고 기존 로그는 읽기만 합니다. 새 빌드는 각각 별도 CLI 프로세스를 사용합니다.

```powershell
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
dotnet tool restore --configfile NuGet.Config
dotnet restore AIRSharp.sln --locked-mode
dotnet build AIRSharp.sln -c Release --no-restore
dotnet test AIRSharp.sln -c Release --no-build --no-restore
$run = 'artifacts/cil-replay-' + [guid]::NewGuid().ToString('N')
& ./.tooling/specify/Scripts/python.exe -B scripts/replay-cil-study.py --output $run
```

기능 001 회귀는 `python -B tests/acceptance/acceptance.py --phase all --output artifacts/cil-repro-004-core001-new`로 실행합니다. 기능 003 회귀는 `./scripts/test-external-references.ps1 -IncludeRejections`로 실행합니다. [기능 001 환경 설정](CORE001-ACCEPTANCE.md) / [기능 003 환경 설정](EXTERNAL003-ACCEPTANCE.md)

정규화 범위는 직접 CIL에서 지원하는 부호 있는 조건 비교입니다. 다른 의미 표현이 모두 동일한 바이너리로 수렴하는지는 이 실험에서 확인하지 않았습니다. 바이너리 재현은 검증한 SDK와 대상 참조, PE 설정 및 도구 버전에 한정합니다. [고정 실험 환경](evidence/cil004/environment.json) / [데이터 모델](../specs/004-cil-reproducibility/data-model.md)
