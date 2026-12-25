# QuoteDesk 의존성 조회와 실험 재현

## 준비한 자료로 계약 탐색

Windows의 저장소 루트에서 Python 3과 기존 실험 코퍼스로 실행합니다. 인덱스를 작성할 때 표시하는 SHA-256은 별도 승인 자료에 보관합니다. 실행할 때 방금 읽은 인덱스의 해시를 그대로 신뢰하면 사후 변경을 검출할 수 없습니다.

```powershell
$case = 'artifacts/maintenance-scale-012-literal'
$catalog = "$case/scale-100/air"
$index = "$case/scale-100/index.json"
$lock = Get-Content "$case/inputs.json" -Raw | ConvertFrom-Json
$expected = $lock.locks.'artifacts/maintenance-scale-012-literal/scale-100/index.json'
python -B scripts/air_context.py query $catalog --index $index --index-sha256 $expected --profile metro_partner --read rate shipping coupon vat_numerator
```

지정한 네 공개 함수와 식이 호출하는 함수 여섯 개의 계약과 본문을 반환합니다. 값에 외부 호출이나 선언을 포함하는 AIR 0.2는 거부합니다. 승인 자료 안의 인덱스 SHA-256과 인덱스가 가리키는 AIR 및 계약의 바이트를 대조합니다.

## 빌드와 독립 검증

.NET 10 SDK, Python 3, ripgrep, Ubuntu WSL의 기존 AIRSharp 격리 환경을 사용합니다. 부과되는 제약과 런타임 버전은 scripts/run-isolated.sh에서 확인할 수 있습니다. 아래 절차에서 새 이름을 사용하면 이전 증거를 보존합니다.

```powershell
$case = 'artifacts/maintenance-scale-012-reproduction'
dotnet build scripts/experiments/maintenance-scale/Build/Build.csproj -c Release -p:RestoreLockedMode=true
dotnet build scripts/experiments/maintenance-scale/Guest/Guest.csproj -c Release -p:RestoreLockedMode=true
python -B scripts/experiments/maintenance-scale/corpus.py $case
python -B scripts/experiments/maintenance-scale/runtime.py $case --workers 6
python -B scripts/experiments/maintenance-scale/verify_tools.py $case "$case/tool-verification.json"
```

## 독립 Codex 재표집과 비용 계산

기존 ChatGPT 로그인으로 실행합니다. 아래 명령은 새로운 모델 추론을 요청하므로 기존 비용과 결과를 재현하는 계산과 구별합니다. 명령에 --literal-find를 지정하면 보완 프로토콜을 적용합니다.

```powershell
python -B scripts/experiments/maintenance-scale/experiment.py $case --workers 3 --literal-find
python -B scripts/experiments/maintenance-scale/measure.py "$case/summary.json" $case
```

기존 추론을 재사용해 수치만 확인할 때는 저장소 루트에서 measure.py의 첫 번째 인자로 새 요약 파일을 지정합니다. 이어서 artifacts/maintenance-scale-012-verified와 artifacts/maintenance-scale-012-literal을 인자로 전달합니다. 기능 012 보고서에 초회 실험과 보완 실험의 분모 및 현지 증거 위치를 기록했습니다.
