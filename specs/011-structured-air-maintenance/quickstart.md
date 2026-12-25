# 승인된 구조 편집과 QuoteDesk 실행

## 해시를 고정한 분기 삽입

QuoteDesk의 세 번째 편집에서는 기존 쿠폰 분기에 100,000원 이상일 때의 5,000원 공제를 삽입합니다. 새 조건이 거짓이면 기존 식을 그대로 평가합니다. 승인자가 미리 생성한 권한 파일에는 원본·계약·대상 구조의 SHA-256과 허용 연산이 들어 있습니다. 편집 제안에는 이 권한을 부여하는 권위가 없습니다. [실제 분기 삽입 제안과 영수증](../../docs/evidence/structured-maintenance011/stage-3-example.json)

다음은 검증된 세 번째 편집을 다른 새 파일로 재현하는 예시입니다. Release 빌드 및 WSL Ubuntu 격리 환경을 사용합니다.

```powershell
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
$env:DOTNET_CLI_HOME = Join-Path $PWD '.tooling/dotnet'
$env:NUGET_PACKAGES = Join-Path $PWD '.tooling/nuget/packages'
$stage = 'artifacts/structured-maintenance-011/stage-3'
$contract = 'specs/011-structured-air-maintenance/fixtures/baseline.contract.json'
$contractHash = (Get-FileHash $contract -Algorithm SHA256).Hash.ToLowerInvariant()
$approvalHash = (Get-FileHash "$stage/authorization.json" -Algorithm SHA256).Hash.ToLowerInvariant()
$caseHash = (Get-FileHash "$stage/function-cases.json" -Algorithm SHA256).Hash.ToLowerInvariant()
python -B scripts/air_edit.py "$stage/before.air.json" --contract $contract --contract-sha256 $contractHash --approval "$stage/authorization.json" --approval-sha256 $approvalHash --proposal "$stage/proposal.json" --cases "$stage/function-cases.json" --cases-sha256 $caseHash --output "$stage/replay-new.zip"
```

편집기는 승인 후보, 적용 계약과 인수 영수증을 ZIP에 담습니다. 같은 디렉터리의 새 경로에 내용 작성이 끝난 파일만 게시하므로 하드 링크를 지원하는 파일시스템을 사용합니다. 기준 파일과 기존 결과를 덮어쓰지 않습니다. 외부 참조 추가에는 기존 방식으로 승인한 외부 계약과 자산 디렉터리 및 격리용 케이스를 함께 지정합니다. 계약 변경에는 승인자가 별도로 고정한 새 계약과 해시를 전달합니다. [도구와 옵션](../../scripts/air_edit.py)

## 정책 3 Windows 앱

.NET 10 ASP.NET Core Runtime이 설치된 Windows x64에서 실행 폴더를 그대로 두고 해당 `QuoteDesk.exe`를 두 번 클릭합니다. **예제 불러오기**를 누르면 신규 정책을 확인할 수 있습니다. 발행 목록의 기존 견적은 저장된 당시 금액을 표시합니다. 수정본과 복제본은 신규 정책으로 계산합니다.

| 화면 | 실행 파일 | 정책 3 PDF |
| --- | --- | --- |
| 대화형 | [QuoteDesk.exe](../../artifacts/structured-maintenance-011/apps/conversation/current/QuoteDesk.exe) | [132,800원 견적](../../artifacts/structured-maintenance-011/qa/conversation/revision-quote.pdf) |
| Spec Kit | [QuoteDesk.exe](../../artifacts/structured-maintenance-011/apps/speckit/current/QuoteDesk.exe) | [132,800원 견적](../../artifacts/structured-maintenance-011/qa/speckit/revision-quote.pdf) |

[검증 결과와 재현 방법](../../docs/evidence/structured-maintenance011/report.md)
