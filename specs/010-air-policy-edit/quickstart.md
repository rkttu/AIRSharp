# 승인 기준에 따른 정책 상수 변경

아래 예제의 초기 수수료는 25입니다. 정책 문서에는 본문과 이름 있는 i32 및 bool 상수를 명시합니다. 본문 속 `$handling`은 i32 상수의 사용 위치를 나타냅니다. `$enabled`는 bool 상수입니다. 변환기는 이 위치를 AIR 상수로 바꾸고 실제 흐름은 AIR의 checked 산술과 지연 분기를 사용합니다. [입력 예제](example.policy.json) [승인 계약](example.contract.json)

## 새 후보 생성

신뢰하는 하네스가 기준 바이트와 편집할 이름을 정하고 권한 파일을 고정합니다. 예제에서는 `handling`만 허용합니다. 인가를 받아 변경 제안 파일을 적용하면 본문과 `enabled`는 그대로 유지한 채 `handling`을 40으로 교체합니다. 적용과 생성 명령은 기존 AIR 검증기에 승인 계약과 지정된 해시를 전달합니다. 출력은 기존 파일이 없는 경로에 생성합니다. [변경 제안 예제](example.patch.json) [실행 도구](../../scripts/air_policy.py)

```powershell
$spec = 'specs/010-air-policy-edit'
$out = 'artifacts/policy-example-new'
New-Item -ItemType Directory $out
$contract = "$spec/example.contract.json"
$source = "$spec/example.policy.json"
$contractHash = (Get-FileHash $contract -Algorithm SHA256).Hash.ToLowerInvariant()
python -B scripts/air_policy.py inspect $source --allow handling |
    Set-Content "$out/authorization.json" -Encoding utf8NoBOM
$authorizationHash = (Get-FileHash "$out/authorization.json" -Algorithm SHA256).Hash.ToLowerInvariant()
python -B scripts/air_policy.py apply $source --entry evaluate --contract $contract --contract-sha256 $contractHash --authorization "$out/authorization.json" --authorization-sha256 $authorizationHash --patch "$spec/example.patch.json" --out "$out/edited.policy.json"
python -B scripts/air_policy.py emit "$out/edited.policy.json" --entry evaluate --contract $contract --contract-sha256 $contractHash --out "$out/candidate.air.json"
```

참조할 함수가 있으면 사전에 승인한 AIR 0.1 라이브러리를 `--library`와 `--library-sha256`으로 고정합니다. 예를 들어 승인 라이브러리의 함수 ID가 `credit`이라면 `(credit amount member)`를 사용합니다. 고정한 복수 함수나 외부 라이브러리 배포의 계약 조건은 기존 AIR 검증 경로에서 처리합니다.

도구 영수증은 인수 상태를 `not-run`으로 남깁니다. 예제는 금액 10에서 35가 50으로 바뀌고, 음수 반환과 i32 최댓값의 checked 실패는 유지합니다. 독립 인수 시험에서 이 결과를 원본 참조 실행기, 직접 CIL 및 Wasmtime으로 비교할 수 있습니다. [회귀 및 격리 실행 스크립트](../../scripts/experiments/policy-economics/check.py)
