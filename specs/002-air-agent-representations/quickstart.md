# Quickstart: Agent Representation Experiment (planned)

이 명령은 명세이며 현재 실행 가능한 AIR# 구현이 아닙니다.

## Conversion and equivalence

```sh
cd specs/002-air-agent-representations/fixtures
air transcode sample.air.sexp --from sexpr-positional-v1 --to json-object-v1 --out normalized.air.json --json
air transcode normalized.air.json --from json-object-v1 --to air-dsl-v1 --out output.air --json
air inspect normalized.air.json --format json-object-v1 --function add --node sum --json
```

같은 모델을 sample.air.json(A), sample.tuple.json(B), sample.air.yaml(C), sample.air.sexp(D1), sample.role.sexp(D2), sample.air(E)로 읽으면 정규 JSON과 의미 해시가 일치합니다. fixture의 기준 계약 및 코퍼스는 001에 있습니다.

## Semantic editing

```sh
# 하네스가 현재 승인 기준 및 계약의 기대 해시를 외부에서 제공
test -n "$APPROVED_CONTRACT_SHA256" || exit 1
test -n "$EXPECTED_BASE_SHA256" || exit 1
air patch sample.air.json --patch patch-swap-add.json \
  --contract ../../001-air-core/fixtures/sample.contract.json \
  --approved-sha256 "$APPROVED_CONTRACT_SHA256" \
  --expected-base-sha256 "$EXPECTED_BASE_SHA256" \
  --allow-node add:sum --out swapped.air.json --json
```

정상 요청은 기존 Add의 피연산자 위치만 교체한 새 후보를 생성합니다. 기준 및 계약의 파일 해시를 보존합니다. 실행 전에는 인수 성공을 표시하지 않습니다. 별도의 `patch-drift.json`은 Add를 Sub로 변경하며 정적 계약은 여전히 맞지만 001의 기대값을 위반합니다. conformance로 두 경로 및 참조 실행기의 결과를 평가합니다.

```sh
air conformance swapped.air.json \
  --contract ../../001-air-core/fixtures/sample.contract.json \
  --approved-sha256 "$APPROVED_CONTRACT_SHA256" \
  --cases ../../001-air-core/fixtures/sample.cases.json \
  --approved-cases-sha256 "$APPROVED_CASES_SHA256" \
  --out artifacts/accepted-candidate --json
```

실제 실행은 제한된 별도 환경을 요구합니다. 패치 성공은 승인 원본의 변경을 뜻하지 않습니다.

## Run the experiment

[experiment.md](experiment.md)의 과제, 모델, 권한, 토큰·재시도 예산을 승인하고 설정합니다. 실험 실행기의 구체 CLI와 비용 추적 구현은 T222~T226의 산출물입니다. 모든 미실행/실패 항목을 결과에 표시하고 소유자 승인 전까지 기본 문법을 확정하지 않습니다.
