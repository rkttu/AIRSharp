# 변경 파급 실험 재현

## 고정 가격 모듈과 격리 기준선

Windows에서 저장소 루트와 Ubuntu WSL의 AIRSharp 격리 환경을 사용합니다. 아래 명령은 새 산출물 폴더에만 자료를 씁니다. 기존 결과를 검토하려면 artifacts/maintenance-fanout-013-run을 사용합니다.

```powershell
$study = 'artifacts/maintenance-fanout-013-reproduction'
dotnet build scripts/experiments/maintenance-scale/Build/Build.csproj -c Release -p:RestoreLockedMode=true
dotnet build scripts/experiments/maintenance-scale/Guest/Guest.csproj -c Release -p:RestoreLockedMode=true
python -B scripts/experiments/maintenance-fanout/baseline.py $study --workers 6
python -B scripts/experiments/maintenance-fanout/verify.py $study "$study/tool-verification.json"
```

## 승인한 역방향 의존성 조회

코퍼스를 고정할 때 inputs.json에 인덱스의 승인 해시를 기록합니다. 조회 결과는 실제 참조 파일에서 구성한 직접 소비자와 변경 없이 다시 실행할 출력 모듈을 구분합니다.

```powershell
$approved = (Get-Content "$study/inputs.json" -Raw | ConvertFrom-Json).index
python -B scripts/experiments/maintenance-fanout/workspace.py $study query --label Helvetia --approved-sha256 $approved --list
```

## 기존 로그인으로 새 표본 수집

아래 실험은 기존 로그인 세션에 실제 추론을 요청합니다. 측정값만 재계산하려면 마지막 줄에 기존 산출물 경로를 전달합니다.

```powershell
python -B scripts/experiments/maintenance-fanout/study.py $study --workers 3 --compilers 6
python -B scripts/experiments/maintenance-fanout/stats.py $study "$study/summary.json"
python -B scripts/experiments/maintenance-fanout/audit.py $study "$study/propagation-audit.json"
```

trial.json은 호출별 토큰과 시간, 조회 및 적용 결과를 담습니다. 각 시행의 attempts 디렉터리에서 실제 경로, 승인 편집과 변경 후보 DLL, 독립 오라클과 격리 결과를 확인할 수 있습니다. 최종 보고서와 여러 규모의 집계는 [기능 013 실측 보고서](../../docs/evidence/maintenance-fanout013/report.md)에서 확인할 수 있습니다.
