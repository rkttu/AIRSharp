# Tasks: AIR# Agent Representations and Semantic Editing

**Input**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md), [experiment.md](experiment.md), [representations.md](contracts/representations.md), [patch.md](contracts/patch.md)

**Status**: Not started. 기능 001의 검증 결과 및 소유자의 명세 승인을 전제로 합니다.

## Phase 1: Setup

- [ ] T201 [G201] 헌법, 코덱 6개 프로필, 비교 실험과 패치 권한의 승인 여부를 확인하고 research.md에 기록합니다.
- [ ] T202 [P] 기능 001의 불변 모델, 검증기, 정규 코덱과 공개 CLI의 회귀 기준을 고정합니다. (FR-201, FR-202, FR-214; SC-205)
- [ ] T203 [P] YAML 파서 후보, 순수 파서 인터페이스, 제약 생성 지원 및 로컬/클라우드 모델 사용 권한을 검토합니다. 외부 비용은 승인 전에 발생시키지 않습니다.

## Phase 2: Foundation

- [ ] T204 `src/AIRSharp.Encoding.Abstractions/`에 CodecProfile.id/profileVersion/semanticVersion, EncodingReceipt, 위치 맵과 닫힌 입출력 계약을 구현합니다. (FR-201, FR-206; data-model.md)
- [ ] T205 `tests/AIRSharp.EncodingTests/`에서 seed 및 확대 fixture의 공통 기대 모델(바이트 및 해시)과 잘못된 입력을 독립적으로 작성합니다. (SC-201, SC-202)
- [ ] T206 `src/AIRSharp.Encoding.Json/`의 A 기준 코덱을 재사용하고 모든 정규 표현 및 하위 호환성을 회귀 확인합니다. (FR-202, FR-214)
- [ ] T207 모든 코덱에 공통 원시/디코딩 후 크기, 깊이, 노드 제한 및 형식별 fail-closed 오류 모델을 적용합니다. (FR-204, FR-206)

## Phase 3: User Story 1 - 코덱 동등성

- [ ] T208 [P] [US1] `src/AIRSharp.Encoding.TaggedJson/`에서 B의 position 및 arity를 검사하고 가역 코덱을 구현합니다. (FR-203, FR-204)
- [ ] T209 [P] [US1] `src/AIRSharp.Encoding.RestrictedYaml/`에서 C의 YAML 이벤트 및 명시한 제한을 검사하는 코덱을 구현합니다. (FR-203, FR-204)
- [ ] T210 [P] [US1] `src/AIRSharp.Encoding.SExpressions/`에서 D1의 닫힌 atom 및 리스트 문법을 구현합니다. (FR-203, FR-204)
- [ ] T211 [US1] 같은 프로젝트에서 D2의 역할 명시형 문법 및 역할 고유성/순서를 구현합니다. (FR-203, FR-204)
- [ ] T212 [P] [US1] `src/AIRSharp.Encoding.Dsl/`에서 E의 EBNF 기반 파서와 가역 코덱을 구현합니다. (FR-203, FR-204)
- [ ] T213 [US1] `src/AIRSharp.Cli/`에 transcode 및 inspect, 형식 지정, 신규 파일 게시를 구현합니다. EncodingReceipt의 sourceProfile/targetProfile/rawInputSha256/canonicalSha256/outputSha256/validationStatus를 기록합니다. (FR-202, FR-205, FR-206; data-model.md)
- [ ] T214 [US1] 모든 프로필에서 양성 20개 이상의 모델을 encode/decode하여 정규 바이트와 해시 및 참조 실행기/백엔드 인수 결과를 비교합니다. (SC-201)
- [ ] T215 [US1] 코덱별 음성 10개 이상과 공통 의미 음성 20개 이상을 독립적으로 검증합니다. 과도한 중첩, 버전 오류, 중복 키, 잘못된 위치, 금지된 YAML 기능, 역할 교환 등을 포함합니다. (FR-204, SC-202)

**Checkpoint**: G202 동등성 및 거부 동작 검증. 코덱이 독립적인 실행 의미를 도입하지 않습니다.

## Phase 4: User Story 2 - 의미 기반 편집

- [ ] T216 [P] [US2] `tests/AIRSharp.SemanticEditingTests/`에 seed 패치 및 확대 양성/음성 사례를 독립적으로 작성합니다. (FR-207~FR-209, SC-203)
- [ ] T217 [US2] `src/AIRSharp.SemanticEditing/`의 SemanticPatch.patchVersion/operation/moduleId/baseHash/functionId/targetNodeId/expectedSubtreeHash/replacement에 대한 닫힌 봉투 검증을 구현합니다. (FR-207; data-model.md)
- [ ] T218 [US2] 신뢰 기준 해시, 외부 승인 계약 및 독립 수정 범위 권한의 검증, 대상 검색과 루트 ID 보존, 중복 및 범위 검사, 불변 서브트리 교체를 구현합니다. (FR-208, FR-209)
- [ ] T219 [US2] 공통 의미 및 보호 계약 재검증, 기준 버전 재검사, 원자적 후보 기록을 구현합니다. PatchReceipt의 기준/후보/대상 해시와 diagnostics/acceptanceStatus를 기록합니다. (FR-208, FR-210; data-model.md)
- [ ] T220 [US2] `src/AIRSharp.Cli/`에 patch 명령 및 오류 코드, 기존 파일 보존 검사를 구현합니다. 후보 승격 기능을 추가하지 않습니다. (FR-207~FR-210)
- [ ] T221 [US2] 양성 10개 및 음성 20개 이상을 검증하고, 업무 회귀 fixture의 정적 후보 생성 성공 및 독립 인수 실패가 구분되는지 확인합니다. (SC-203)

**Checkpoint**: G203. 원본 및 정책 불변성, 충돌/범위 제한, 독립 인수 결과 확인.

## Phase 5: User Story 3 - 통제된 비교 실험

- [ ] T222 [P] [US3] `experiments/air-representations/`에서 20개 이상 create/edit 짝 과제, 기준 모델, 보호 코퍼스, 독립 기대값, 비교군 및 예산을 사전 등록합니다. (FR-211, FR-212; experiment.md)
- [ ] T223 [US3] ExperimentTrial의 모델, 프로필, generationMode, editMode, 토큰 usage/결과/드리프트/terminalStatus 수집기 및 공급자 미보고 값의 null 처리를 구현합니다. (FR-211; data-model.md)
- [ ] T224 [US3] 자유 생성 실험 A와 지원 가능한 제약 생성 실험을 별도로 실행합니다. 모델별 반복 조건, 실패 및 재시도 비용을 포함합니다. (FR-212, SC-204)
- [ ] T225 [US3] 실험 B에서 전체 재작성과 패치를 동일 목표 및 변경 허용 범위로 비교합니다. (FR-212, SC-204)
- [ ] T226 [US3] 실험 결과의 최초·최종 성공률, 범위 밖 변경률, 누적 토큰, 시간, 분포 및 불확실성을 분석하고 SelectionRecord에 기록합니다. (FR-213, SC-204; data-model.md)
- [ ] T227 [US3] 001의 전체 회귀 테스트, 기존 CLI/API, 정규 JSON 해시 및 백엔드 결과를 확인하고 비교 실험과 함께 독립 소유자 검토를 요청합니다. (FR-214, SC-205)
- [ ] T228 [G205] 채택 또는 유보 결정을 기록합니다. 승인 없는 기본 문법 변경, 과제/정책의 사후 변경을 수행하지 않습니다. (FR-213, SC-205)

## Dependencies & Execution Order

T201 승인 및 001 수용이 선행 조건입니다. T204~T207 이후 T208~T212를 진행합니다. T211은 T210에 의존합니다. T213은 모든 코덱 구현 이후, T214/T215는 T213 이후입니다. T216~T221은 001 기준 및 공통 코덱 검증에 의존합니다. T222는 실험 설계 승인을 받은 후 선행할 수 있으며 T224/T225는 기능 구현과 양성/음성 검증 후 실행합니다. T227/T228은 모든 실험과 회귀 검증 이후입니다. 모델 사용 권한을 얻지 못하면 미실행으로 기록하고 채택 결정을 유보합니다.
