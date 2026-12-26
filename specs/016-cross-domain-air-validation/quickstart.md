# 기능 016 실험 재현

2026년 12월 26일 실행의 입력과 판정은 등록된 SHA-256으로 확인할 수 있습니다. 아래 명령은 새 추론 요청 없이 증거를 확인하거나 이미 받은 응답을 다시 격리 실행합니다. [사전 등록](../../docs/evidence/cross-domain016/preregister.json)

## 로컬 도구와 승인 원본 재생성

Windows .NET 10 SDK와 Python이 필요합니다. 기존 WSL Ubuntu 격리기는 .NET 10.0.15, systemd 사용자 단위 및 bubblewrap을 사용합니다. 다음 명령으로 빌드 도구를 준비하고 원본을 별도 폴더에 재생성합니다. [격리 실행기](../../scripts/run-isolated.sh)

```powershell
dotnet build scripts/experiments/maintenance-scale/Build/Build.csproj -c Release
dotnet build scripts/experiments/maintenance-scale/Guest/Guest.csproj -c Release
python -B scripts/experiments/replay_cross_domain016.py freeze artifacts/cross-domain016-recreated
```

## 저장된 최초 응답의 재실행

다음 명령은 기존 모델 응답을 읽어 승인과 실제 두 단계 CIL 검증을 새 폴더에 기록합니다. 기존 실험 원장과 판정은 그대로 사용합니다. [재실행 코드](../../scripts/experiments/replay_cross_domain016.py)

```powershell
python -B scripts/experiments/replay_cross_domain016.py trial artifacts/cross-domain016-replay --id inventory-1-n1-r1 --arm api
```

## 집계와 기존 회귀 검증

집계는 최초 요청과 재시도의 원장을 읽습니다. 음성 대조와 AIRSharp 회귀는 다음 명령으로 재현합니다. [집계 코드](../../scripts/experiments/cross-domain/measure016.py)

```powershell
python -B scripts/experiments/cross-domain/study016.py verify
python -B scripts/experiments/verify_cross_domain016.py --output artifacts/cross-domain016-offline-replay
python -B scripts/experiments/cross-domain/measure016.py artifacts/cross-domain016-summary
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
dotnet test AIRSharp.sln -c Release --no-restore
```

## 새 추론과 별도 승인

라이브 실행 진입점은 `study016.py run --approved`입니다. 기존 `live` 폴더가 있으면 추가 지출을 막기 위해 시작을 거부합니다. 새 코호트는 별도 측정 폴더와 예산, 요청별 토큰 한도 확인을 전제로 합니다. 키는 승인된 호출 프로세스의 메모리에서만 사용합니다. [계획과 예산](plan.md)
