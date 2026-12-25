# Research: Representation Selection (draft)

## Decision 1 - Semantic model before serialization

표준 의미의 모델과 정규 저장 인코딩, 모델에게 보여주는 표현, 편집 프로토콜을 분리합니다. JSON은 현재 저장과 API의 기준으로 유지하지만 AI 문법으로 최적이라는 결론은 내리지 않습니다. JSON의 중복 키 정책과 정규화 규격을 참고하되 001의 제한된 정규화 규칙을 유지합니다.

Sources: [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259), [RFC 8785](https://www.rfc-editor.org/rfc/rfc8785), [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [llama.cpp Grammar](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md).

## Decision 2 - Comparable candidate profiles

| 형식 | 연구 가설 | 범위 |
| --- | --- | --- |
| JSON 객체 | 명시적인 역할과 구조 제약 생태계 | 기준 |
| JSON 태그 배열 | 반복 키를 줄여 출력량 감소 | 필수 실험 |
| 제한 YAML | 인간 검토의 편의와 들여쓰기 비용 | 필수 실험 |
| 위치 S-expression | 작은 문법과 트리 대응 | 필수 실험 |
| 역할 명시 S-expression | 위치 착오 감소 가능성 | 필수 실험 |
| AIR DSL | 목적에 맞는 어휘와 오류 위치 | 필수 실험 |
| XML | 명시적 시작·종료 및 스키마 | 검토 |
| KDL | 노드 기반 문서 표현 | 검토 |
| TOML | 설정 지향 구조 | 검토 |
| TOON | 균일한 표 형식에서 효율적 | 심볼 및 진단 목록 시험 후보 |

YAML은 전체 언어를 수용하지 않습니다. TOON의 데이터 질의 연구 결과는 IR 구현 생성 성능의 근거로 직접 사용하지 않습니다. WebAssembly의 folded instruction은 S-expression 구조와 역할 명시의 선례이지만 AIR#이 WAT의 실행 의미를 채택하는 것은 아닙니다.

Sources: [YAML 1.2.2](https://yaml.org/spec/1.2.2/), [XML 1.0](https://www.w3.org/TR/xml/), [TOML](https://toml.io/en/), [KDL](https://kdl.dev/spec/), [TOON specification](https://github.com/toon-format/spec), [WebAssembly text instructions](https://webassembly.github.io/spec/core/text/instructions.html), [TOON empirical evaluation](https://doi.org/10.1109/ACCESS.2026.3707409).

## Preliminary byte comparison (2026-12-25)

기능 001의 Add, Choose, Less 3개 함수에서 출력 끝의 줄바꿈을 제거하고 UTF-8 바이트 수를 측정했습니다. 이전 대화에서 같은 정보를 보존하는 표현으로 수행한 측정값입니다.

| 표현 | 바이트 | 특성 |
| --- | ---: | --- |
| JSON (들여쓰기) | 2234 | 객체 중심 |
| JSON (압축) | 1050 | 기준 |
| YAML (이전 일반 블록 출력) | 1143 | 현 제한 프로필과 동일하지 않을 수 있음 |
| XML (압축) | 1044 | 노드 및 역할 태그 |
| JSON (태그 배열) | 478 | 위치 기반 |
| S-expression (위치 기반) | 354 | 위치 기반 |

바이트 수는 LLM 토큰 수가 아닙니다. 당시 실행 환경에는 실제 토크나이저가 없었고 생성 성공률은 측정하지 않았습니다. 002에서 새로 정의한 프로필의 fixture를 재측정했습니다. 의미 모델을 동일하게 복원하는지 작성 검토용 Python 변환 점검으로 대조했습니다. 아래 값은 말미 LF 제외 바이트 수이며 들여쓰기 형태가 프로필마다 다르므로 별도의 토큰 실험을 대체하지 않습니다.

| 프로필 | 바이트 |
| --- | ---: |
| json-object-v1 | 1050 |
| json-tuple-v1 | 478 |
| yaml-restricted-v1 | 1341 |
| sexpr-positional-v1 | 354 |
| sexpr-role-v1 | 549 |
| air-dsl-v1 | 460 |

원시 해시와 기대 정규 해시는 [expected-results.json](fixtures/expected-results.json)에 기록했습니다. 실제 토큰화, 모델 생성, 코덱 구현, 컴파일러나 Spec Kit 명령의 검증은 수행하지 않았습니다.

## Decision 3 - Compare total acceptance cost

최종 수용까지의 입력, 출력, 재시도, 진단, 제약 및 도구 스키마 비용을 분리합니다. 쌍으로 대응한 과제에서 정책 위반, 타입 오류, 범위 밖 의미 변경, 업무적 실패를 구분합니다.

## Decision 4 - Semantic editing

전체 프로그램 재작성과 분리하여 단일 노드의 기대 해시를 가진 교체 요청을 시험합니다. 의미 모델 내의 경계와 계약을 강제하되 업무적 드리프트의 완전한 제거를 약속하지 않습니다. 조직과 기술에 대한 승인 없는 정책 변경은 지원하지 않습니다.

## Questions to resolve after measurements

- 위치형 대비 역할형 문법의 토큰 절감 및 분기 착오 차이
- 모델별 제약 생성 지원과 적합한 출력 스키마
- 전체 재작성 대비 부분 패치의 유효성, 영향 범위 및 재시도 비용
- 정규 JSON 외 저장 형식이 필요한 규모와 메타데이터
- 제약된 DSL의 학습용 예시 및 문법 오버헤드
- 승인한 기본 문법의 선택 또는 모델별 복수 프로필의 유지

실제 모델 출력, 토크나이저, CLI 및 백엔드는 이번 개정에서 실행하지 않았습니다.
