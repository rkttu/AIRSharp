# Tasks: AIR# Core v0.1

**Input**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md), [research.md](research.md), [CLI Contract](contracts/cli.md)

**Status**: Not started. 명세 승인 이전에는 구현을 시작하지 않습니다.

## Phase 1: Setup

- [ ] T001 [G1] 프로젝트 소유자와 헌법, 명세, v0.1 범위, 명칭, 승인 정책 및 인수 코퍼스의 소유권을 확정합니다. 결정 로그를 `specs/001-air-core/research.md`에 남깁니다.
- [ ] T002 AIRSharp.sln, global.json, Directory.Build.props 및 plan.md의 프로젝트 경계를 구성하고 .NET 10 SDK, Nullable, 분석기 경고 정책 및 테스트 도구 버전을 고정합니다.
- [ ] T003 [P] CI의 정책·코퍼스 읽기 전용 전달, 별도 승인 기대 해시, 의존성 고정, 격리 실행 환경의 구성 요건을 정의하고 `tests/AIRSharp.AcceptanceTests/`에서 검증합니다. (FR-013, FR-015)
- [ ] T004 [P] seed fixtures를 승인 전 검토하고 양성/음성 20건씩, 고정 시드 차분 코퍼스 최소 100건으로 확장할 인수 계획을 `tests/AIRSharp.AcceptanceTests/`에 작성합니다. 기대 결과는 구현과 독립적으로 계산하고 소유자 승인을 받습니다. (SC-001, SC-002)

**Checkpoint**: G1 승인 완료, 개발 도구와 보호 정책 전달 경로 확립.

## Phase 2: Foundational (Blocking Prerequisites)

- [ ] T005 [P] `tests/AIRSharp.UnitTests/`에 중복 속성, 지원하지 않는 버전, 모듈·함수·표현식 ID 및 제한 관련 실패 테스트를 작성합니다. (FR-001, FR-005)
- [ ] T006 `src/AIRSharp.Core/`에서 직렬화에 독립적인 AIRModule.schemaVersion, AIRModule.moduleId, Function.id, Function.name, Function.parameters, Function.returns, Function.effects, Function.failures, Expression.id, Expression.op 및 Parameter.id/type에 대한 닫힌 불변 모델을 구현합니다. (FR-001, FR-002; data-model.md)
- [ ] T007 `src/AIRSharp.Encoding.Json/`에서 문서 크기, JSON 중복 속성/숫자 토큰, 파서 깊이 및 스키마 검사를 수행하는 입력기를 구현합니다. AIRModule.functions 및 Function.body의 개수/깊이 제한을 적용합니다. (FR-001, FR-005; data-model.md)
- [ ] T008 `src/AIRSharp.Core/`에서 정규 JSON, SHA-256, 원시/정규/함수 본문 해시 생성 기능을 구현하고 속성 순서 테스트를 작성합니다. (FR-011; data-model.md)
- [ ] T009 `src/AIRSharp.Core/`에 CLI 진단 코드, JSON Pointer, 종료 상태, 실패 기록 모델을 구현합니다. (FR-010; contracts/cli.md)
- [ ] T010 [P] `tests/AIRSharp.UnitTests/`에 승인 계약의 서명 불일치, 기대 해시 위조, 승인되지 않은 실패 집합 및 계약 밖 함수 테스트를 작성합니다. (FR-004, FR-013)

## Phase 3: User Story 1 - 후보 수용 및 거부 (Priority P1)

**Goal**: 잘못된 IR과 승인 계약 위반을 실행 전 탐지합니다.

**Independent Test**: validate를 사용하여 유효 샘플과 모든 음성 코퍼스를 판정합니다.

- [ ] T011 [US1] `src/AIRSharp.Validation/`에서 Function.body, Expression의 op별 필드, Expression.parameter/function/args 및 i32/bool 타입을 확인하는 방문자를 구현합니다. (FR-002, FR-006; data-model.md)
- [ ] T012 [US1] 동일 모듈 함수 참조, 순환 검출, 역위상 정렬, 보수적인 overflow 추론, Function.failures 및 Function.effects 검사를 구현합니다. (FR-003, FR-004; data-model.md)
- [ ] T013 [US1] `src/AIRSharp.Validation/`에서 ApprovedContract.schemaVersion/moduleId/functions의 정확한 일치와 allowedFailures 포함 관계, 신뢰 기대 해시를 확인합니다. 외부 효과가 있는 입력을 거부합니다. (FR-004, FR-013; data-model.md)
- [ ] T014 [US1] `src/AIRSharp.Cli/`에 validate 명령 및 진단/종료 상태 계약을 구현합니다. (FR-010)
- [ ] T015 [US1] `tests/AIRSharp.AcceptanceTests/`에서 유효 20건 이상과 무효 20건 이상을 검증하고, 오류 시 실행/게시 시도가 없음을 확인합니다. (SC-001)

**Checkpoint**: G2. 독립 오류 사례를 모두 구분하며 잘못된 후보는 생성 단계에 전달되지 않습니다.

## Phase 4: User Story 2 - 두 백엔드 비교 (Priority P1)

**Goal**: 동일 IR에서 .NET 어셈블리 두 종류를 생성하고 동작을 비교합니다.

**Independent Test**: 세 실행 경로에 같은 고정 코퍼스를 적용합니다.

- [ ] T016 [P] [US2] `tests/AIRSharp.ConformanceTests/`에서 i32 경계, eq/lt/le, 지연 분기, 내부 호출, 오버플로 전파 사례를 먼저 작성합니다. (FR-006, FR-007, FR-012)
- [ ] T017 [US2] `src/AIRSharp.Interpreter/`에 자료형 규칙, 검사 산술, 순서 평가, 호출 프레임 및 고정 연산 예산을 구현합니다. ConformanceCase.arguments/expected 및 결과 정규화를 적용합니다. (FR-006, FR-007; data-model.md)
- [ ] T018 [P] [US2] `src/AIRSharp.Backend.CSharp/`에서 검증 IR에 대한 안전한 C# 생성 및 고정 SDK 빌드를 구현합니다. (FR-008)
- [ ] T019 [P] [US2] `src/AIRSharp.Backend.Cil/`에서 public static 함수 시그니처를 먼저 만들고 typed 표현식에서 IL을 직접 생성합니다. C# 컴파일을 경유하지 않습니다. (FR-009)
- [ ] T020 [US2] `src/AIRSharp.Verification/`에서 예상 공개 API, 어셈블리 및 멤버 참조/명령 허용 목록, ILVerify 실행과 실패 처리를 양쪽 백엔드에 적용합니다. (FR-009, FR-014)
- [ ] T021 [US2] `src/AIRSharp.Cli/`에서 build, 임시 결과 검증, 새 디렉터리 게시 및 BuildReceipt의 해시/버전/판정/진단/산출물 기록을 구현합니다. (FR-010, FR-011; data-model.md)
- [ ] T022 [US2] `tests/AIRSharp.IntegrationTests/`의 도구 부재, IL 거부, 기존 출력 충돌, 실패 전후 계약 해시 보존 테스트를 수행합니다. (FR-009, FR-010, FR-013; SC-003)
- [ ] T023 [US2] 별도 격리 실행기를 통해 승인 코퍼스 기대 해시와 자원 한도를 적용하고, bool/i32 값 및 overflow를 합의한 결과 형태로 수집합니다. 격리 미확인과 예상 밖 예외는 오류로 기록합니다. (FR-012, FR-015)
- [ ] T024 [US2] conformance 명령을 구현하여 고정 시드 코퍼스 100건 이상과 경계값에서 참조 실행기/양 백엔드 결과를 비교합니다. 코퍼스 해시와 실행 환경을 기록합니다. (SC-002, SC-003)

**Checkpoint**: G3. 두 백엔드 모두 의미·API·IL 게이트 통과. 실제 격리가 확인되지 않으면 수용 미완료.

## Phase 5: User Story 3 - 변경 검토와 재현 (Priority P2)

- [ ] T025 [US3] `src/AIRSharp.Cli/`에 compare 명령을 구현합니다. Function.id별 추가/삭제/서명/본문/선언의 차이를 분류하고 자동 등가성 증명을 주장하지 않습니다. (FR-016)
- [ ] T026 [US3] `tests/AIRSharp.IntegrationTests/`에서 같은 입력의 세 번 반복 생성 결과 및 해시를 비교합니다. (SC-004)
- [ ] T027 [US3] 미검증 및 미실행 상태가 성공적인 인수 판정과 구별됨을 확인합니다. (FR-011, FR-015; SC-004)

**Checkpoint**: G4. 정규 IR 및 생성 소스 해시 재현과 동작 동일성 확인.

## Phase 6: Polish & Cross-Cutting Concerns

- [ ] T028 [P] `quickstart.md`의 예정을 실제 CLI 동작과 비교하고 macOS arm64 및 Linux x64 CI 수행 결과를 기록합니다.
- [ ] T029 [P] 제약을 우회하는 입력, 도구 크래시, 타임아웃, 계약 변경의 차단을 추가 시험하고 미해결 결함을 문서화합니다. (FR-013, FR-014, FR-015)
- [ ] T030 같은 업무 요구사항 10개 이상의 비교 실험을 설계하고 모델/시드/프롬프트/도구 버전 및 코퍼스를 고정한 뒤 C#과 AIR 기준 JSON 후보의 결과를 예비 측정합니다. 기능 002에서 다른 표현과 의미 기반 편집의 비교를 확장합니다. 성공률, 위반 검출, 수정 횟수, 토큰, 시간과 실패 원인을 보고합니다. 실험 우위는 선결하지 않습니다. (SC-005)
- [ ] T031 G1~G5의 증거를 대조하고 독립 수용 결정을 받습니다. 승인 없이 명세나 코퍼스를 구현 성공에 맞춰 완화하지 않습니다.

## Dependencies & Execution Order

- Phase 1은 모든 작업보다 앞섭니다. T001 소유자 승인 이전에는 T002 이후의 구현을 시작하지 않습니다.
- T005/T010은 관련 구현과 독립적으로 먼저 작성합니다. T006 이후 T007/T008/T009를 진행합니다.
- US1은 Phase 2 이후 진행하며 T015가 백엔드 입력 신뢰 경계입니다.
- T016/T017은 두 백엔드의 의미적 기준입니다. T018/T019는 T017 이후 병행 가능한 독립 구현입니다.
- T020은 두 백엔드, T021은 T020, T022~T024는 T021과 보호된 코퍼스 및 격리 환경에 의존합니다.
- US3은 공개된 IR 정규화 및 빌드 기록을 사용합니다. T025는 T008 이후 수행할 수 있으나 G4 판정은 G3 이후입니다.
- [P]는 파일 경계가 분리되어 병행할 수 있는 작업입니다. 병행 실행은 필수가 아닙니다.
