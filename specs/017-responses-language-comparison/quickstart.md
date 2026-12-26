# 기능 017 재현 절차

2026년 12월 26일 배정한 실험은 Windows .NET 10 SDK, Python, WSL Ubuntu와 기존 AIRSharp 격리기에서 실행했습니다. 다음 절차는 이미 받은 응답과 독립 오라클을 사용하며 API를 새로 호출하지 않습니다. [사전 등록](../../docs/evidence/responses-language017/preregister.json)

## 검증 도구 빌드

다음 명령으로 직접 CIL 및 C# 빌드 경로와 Roslyn 식 검사를 준비합니다. 재현 환경은 .NET 10.0.15와 systemd 사용자 단위, bubblewrap을 제공하는 기존 WSL Ubuntu입니다. [격리 실행기](../../scripts/run-isolated.sh)

```powershell
dotnet build scripts/experiments/maintenance-scale/Build/Build.csproj -c Release
dotnet build scripts/experiments/maintenance-scale/Guest/Guest.csproj -c Release
dotnet build scripts/experiments/responses-language/Guard/Guard.csproj -c Release
```

## 고정 입력과 산출물 검증

다음 명령은 원래 실험의 기록을 SHA-256으로 확인하고 다른 폴더에 고정된 요청을 재구성합니다. 기능 016의 고정 데이터가 없으면 먼저 `python -B scripts/experiments/replay_cross_domain016.py freeze artifacts/cross-domain016/frozen`으로 복원할 수 있습니다. [기능 016 재현](../016-cross-domain-air-validation/quickstart.md)

```powershell
python -B scripts/experiments/responses-language/replay017.py verify
python -B scripts/experiments/responses-language/replay017.py freeze --output artifacts/responses-language017-recreated
python -B scripts/experiments/responses-language/measure017.py artifacts/responses-language017-summary
```

## 최초 응답의 동일 인수 재실행

두 원본 응답을 다른 폴더에서 다시 컴파일하고 격리 실행하는 예시입니다. 기존 점수는 그대로 남습니다. [실행 및 대조 결과](../../docs/evidence/responses-language017/report.md)

```powershell
python -B scripts/experiments/responses-language/replay017.py trial --id approval-1-n1-r1 --arm cs --output artifacts/responses-language017-replay-cs
python -B scripts/experiments/responses-language/replay017.py trial --id approval-1-n1-r1 --arm air --output artifacts/responses-language017-replay-air
python -B scripts/experiments/responses-language/controls017.py --output artifacts/responses-language017-controls-replay
python -B scripts/experiments/responses-language/diagnose017.py artifacts/responses-language017-diagnostic-replay
```

새 추론은 `study017.py run --approved`의 별도 승인과 요청 원장 확인을 전제로 합니다. 기존 라이브 디렉터리가 있으면 중복 지출을 막기 위해 실행을 거부합니다. [비용 한도](plan.md)
