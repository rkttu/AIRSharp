# AIR 전용 추론과 범용 Codex 비교 재현

## 승인한 컨텍스트의 로컬 조회

저장소 루트의 Python 3에서 기능 013 자료를 읽습니다. inputs.json의 SHA-256은 기능 013의 동결 자료와 대조할 승인값입니다. 아래 조회는 기존 로그인이나 모델을 사용하지 않습니다.

```powershell
$original = 'artifacts/maintenance-fanout-013-run'
$approved = (Get-Content 'docs/evidence/maintenance-fanout013/input-manifest.json' -Raw | ConvertFrom-Json).index
python -B scripts/experiments/air-inference-surface/surface.py $original --label Helvetia --approved-sha256 $approved
```

## 동일 로그인으로 보완 로그와 작업 시행 수집

Codex CLI 0.168.0, 기존 ChatGPT 로그인, .NET 10과 Ubuntu WSL의 기능 013 격리 환경을 사용합니다. 필요하면 [기능 013 기준선](../013-maintenance-fanout/quickstart.md)을 다시 생성합니다. 아래 예시는 새로운 경로를 사용하며 실제 모델 요청을 발생시킵니다. 첫 두 실행은 최소 입력 및 도구 접근의 대조군입니다. 작업 시행은 권한에 맞게 읽기 전용 MCP를 적용한 대조를 사용합니다.

```powershell
$new = 'artifacts/air-inference-014-reproduction'
python -B scripts/experiments/air-inference-surface/control.py "$new/control" --preflight-source "$original/source/cs"
python -B scripts/experiments/air-inference-surface/control.py "$new/control-readonly" --mcp --preflight-source "$original/source/cs"
python -B scripts/experiments/air-inference-surface/study014.py $original $new --workers 3 --compilers 6
```

## 정책 식별자를 도구가 결합하는 보완 실험

본 실험의 원장을 마친 뒤 별도 경로에서 식별자 결합의 보완 실험을 실행합니다. 이 절차에서도 신규 모델 요청을 보냅니다.

```powershell
python -B scripts/experiments/air-inference-surface/control.py "$new/host-bound/control" --host-bound
python -B scripts/experiments/air-inference-surface/study014.py $original "$new/host-bound" --workers 3 --compilers 6 --host-bound
```

## 기존 원장 재계산과 검증

아래 예시는 저장한 결과를 다시 집계합니다. 새 모델 요청을 보내지 않습니다. 승인 주석을 추가하기 전의 MCP 실험이 없는 새 재현에서도 본 실험 수치를 계산할 수 있습니다.

```powershell
$evidence = 'artifacts/air-inference-014'
python -B scripts/experiments/air-inference-surface/measure014.py $evidence "$evidence/summary-recheck.json"
python -B scripts/experiments/air-inference-surface/verify014.py $original $evidence "$evidence/verification-recheck.json"
python -B scripts/experiments/air-inference-surface/verify014.py $original "$evidence/host-bound" "$evidence/host-bound/verification-recheck.json"
```

커밋한 [실측 보고서](../../docs/evidence/air-inference014/report.md)와 보존한 각 시행의 Codex JSONL 투영, MCP 호출, 후보 및 실행 로그를 함께 확인할 수 있습니다.
