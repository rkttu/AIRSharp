# AIR 변경 묶음과 비용 측정의 재현

## 모의 직접 요청과 기존 로그인 점검

Windows에서 저장소 루트를 기준으로 실행합니다. 기존 기능 013의 아티팩트와 Ubuntu WSL 격리 환경을 먼저 준비합니다. 직접 API 명령 두 개는 기본 설정에서 네트워크를 사용하지 않습니다. 실측 호출에는 별도 승인된 프로젝트 키와 과금 결정이 필요합니다.

```powershell
$original = 'artifacts/maintenance-fanout-013-run'
$out = 'artifacts/air-amortization-015-reproduction'
python -B scripts/experiments/air-amortization/responses015.py "$out/direct-api-offline.json"
python -B scripts/experiments/air-amortization/responses015.py "$out/direct-api-plan.json" --planned-requests
python -B scripts/experiments/air-amortization/client015.py "$out/control-final"
```

## 변경 상태의 검증과 실제 추론

이 명령은 기존 로그인에 실제 모델 요청을 보냅니다. 첫 단계에서 최초 설계의 다섯 군을 실행합니다. 이어서 승인 범위를 결합한 보완 군과 캐시 대조를 별도 저장합니다. 지속 세션은 이어가기 군과 그 작동 점검에 사용합니다. 로컬 기록을 검증할 때는 이 실험이 만든 스레드 ID의 숫자 사용량 필드만 읽습니다.

```powershell
python -B scripts/experiments/air-amortization/study015.py $original $out --workers 6 --slots 8
python -B scripts/experiments/air-amortization/usage015.py $out "$out/usage-audit.json"
python -B scripts/experiments/air-amortization/cache_probe015.py $out
python -B scripts/experiments/air-amortization/study015.py $original "$out/scope-bound" --workers 3 --slots 8 --bound
```

## 보존한 자료의 재계산

아래 예시는 기존 실험만 읽고 모델 요청을 보내지 않습니다. 검증 명령은 새 경로에 격리 실행 결과를 남깁니다.

```powershell
$evidence = 'artifacts/air-amortization-015'
python -B scripts/experiments/air-amortization/measure015.py $evidence $original "$evidence/summary-recheck.json"
python -B scripts/experiments/air-amortization/verify015.py $original $evidence "$evidence/verification-recheck.json"
```

보고서는 [기능 015 결과](../../docs/evidence/air-amortization015/report.md)에서 확인합니다. 직접 API의 단일 등록 요청을 수동으로 실행할 때에는 프로젝트의 별도 과금 승인을 먼저 확보한 뒤 docs/evidence/air-amortization015/direct-api-plan.json의 ID를 사용합니다.
