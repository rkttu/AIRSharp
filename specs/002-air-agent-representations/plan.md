# Implementation Plan: Agent Representations and Semantic Editing

**Branch**: `002-air-agent-representations` | **Spec**: [spec.md](spec.md) | **Date**: 2026-12-25

## Summary

기능 001의 불변 공통 모델과 검증기를 변경하지 않고 여러 표면 코덱을 구현합니다. 기준 저장 형식은 정규 JSON입니다. 단일 노드 교체 프로토콜은 원본을 직접 수정하지 않고 검증한 새 후보를 만듭니다. 표현 형식과 편집 방식의 효과를 각각 비교한 실험으로 이후 기본 문법을 선택합니다.

## Technical Context

- Language/Version: C# / .NET 10, 기능 001의 고정 SDK 및 CI
- Dependencies: System.Text.Json, 기능 001 코어와 검증기. YAML은 고정 버전의 .NET 파서를 평가하여 채택하며 이벤트 기반으로 허용하지 않는 문법을 검출합니다. S-expression 및 DSL은 작고 닫힌 문법의 결정론적 파서를 사용합니다. 외부 패키지 선정은 구현 시 확정합니다.
- Testing: xUnit, 왕복 검증, 동등성 코퍼스, 부정 입력, 파서 fuzzing, 단계별 차분 테스트, 독립 실험 과제.
- Storage: 정규 JSON만 구현 원본으로 저장. 다른 프로필은 요청/응답, 화면 표시, 실험 증적에만 사용합니다. 보호 계약과 인수 코퍼스는 그대로 유지합니다.
- Targets: 기능 001의 macOS arm64 및 Linux x64, 동일 격리 조건.
- Scale: 원시 문서 256 KiB, 파싱 중첩 128, 표현식 깊이 32, 노드 수 및 기타 제한은 기능 001과 동일. 파서별 그 이상의 한도를 허용하지 않습니다.

## Constitution Check

| 원칙 | 대응 |
| --- | --- |
| I | 승인 의미와 후보 분리, 정규 원본 하나 |
| II | 닫힌 문법과 결정론적 왕복, 형식 독립 모델 |
| III | 허용하지 않는 문법 및 불명확한 판정을 거부, 패치 충돌과 보호 경계 |
| IV | 기존 검증기와 백엔드 재사용 |
| V | 독립 기대 모델 및 실제 세 실행 경로의 차분 검사 |
| VI | 선택 가설의 사전 등록, 작은 범위의 의미 편집 |
| VII | 프로필 및 도구 버전, 원시·정규·대상 해시 기록 |
| VIII | 토큰과 정확성의 동시 평가, 권한 범위를 벗어난 변경의 실패 폐쇄 |

소유자 승인 및 실제 검증 이전이며 설계 상태만 평가했습니다.

## Planned Source Structure

```text
src/
  AIRSharp.Core/                          # 001 공통 모델
  AIRSharp.Validation/                    # 001 의미 검증
  AIRSharp.Encoding.Json/                 # 001 기준 코덱
  AIRSharp.Encoding.Abstractions/         # 코덱 인터페이스와 위치 맵
  AIRSharp.Encoding.TaggedJson/
  AIRSharp.Encoding.RestrictedYaml/
  AIRSharp.Encoding.SExpressions/          # D1, D2
  AIRSharp.Encoding.Dsl/
  AIRSharp.SemanticEditing/                # 단일 노드 패치
  AIRSharp.Cli/                            # transcode, patch, inspect
tests/
  AIRSharp.EncodingTests/
  AIRSharp.SemanticEditingTests/
  AIRSharp.ConformanceTests/
  AIRSharp.AcceptanceTests/
experiments/
  air-representations/                     # 고정 코퍼스, 실행기, 집계 규격
```

## Implementation Approach

1. **기준 경계**: 코어 모델을 로드한 뒤 CodecProfile으로 명시된 입력을 파싱합니다. 코덱은 읽은 값과 위치를 반환할 뿐 정책 승인, 타입 추론 또는 손실성 수정은 수행하지 않습니다.
2. **공통 정규화**: 의미 검증기를 통해 유효 모델을 확인하고 JSON 기준 코덱으로 정규화합니다. 코덱마다 동일한 모델 정보를 되찾는지 독립 fixture와 해시로 검사합니다.
3. **표현 별 검증**: YAML 이벤트에서 태그, 앵커, 별칭, 복수 문서, 중복 키 등 금지 기능을 확인합니다. JSON 배열, S-expression, DSL에서는 정확한 필드 또는 토큰 순서, 개수, 종료 및 내포 한도를 확인합니다. 코덱은 외부 리소스를 읽거나 내부 코드를 실행하지 않습니다.
4. **변경 프로토콜**: 승인된 기준 읽기 권한과 신뢰할 수 있는 모듈 해시 및 승인 계약을 하네스로부터 받습니다. 대상 함수와 노드를 고유하게 찾고 기대 해시가 일치하는지 검사합니다. 불변 모델에 변경을 적용하고 대상 밖 동일성, 공통 의미, 보호 계약을 확인합니다. 경로가 없는 신규 후보만 원자적으로 게시합니다. 실행 테스트 및 수용 승인은 기존 하네스 책임입니다.
5. **차분 검증**: 각 프로필을 디코딩하여 동일 정규 해시와 동일 세 실행 경로를 확인합니다. 코덱별 버그나 미검증 결과를 다른 프로필의 성공으로 덮지 않습니다.
6. **연구 실험**: [experiment.md](experiment.md)의 과제, 프로필, 실행 조건, 사용량 수집 및 통계 방법을 고정합니다. 형식 비교와 패치 비교를 별도 실험으로 실행합니다.
7. **채택 결정**: 신뢰 게이트와 조건별 결과를 소유자가 검토합니다. 현재 기본은 기준 JSON이고 새로운 AI 표면 문법은 독립 승인 후 기본값을 바꿀 수 있습니다.

## Decision / Complexity Tracking

| 결정 | 근거 | 재검토 |
| --- | --- | --- |
| 001 의미 모델과 002 실험으로 분리 | 기존 코어의 구현 복잡도 및 불확실성 억제 | 공통 모델 기능 확장이 필요한 경우 |
| 정규 JSON 유지 | 검증·해시 및 기존 도구 호환 | 표현 실험 결과 및 저장 방식 검토 |
| S-expression 두 프로필 | 간결성 대비 역할 표기의 영향을 독립 비교 | 결과 보고 후 |
| 단일 노드 원자적 대체 | 권한 및 의미 변경 범위의 추적 | 다중 변경, 병합 요구 발생 후 |
| 후보 6프로필 | 기존 형식과 압축 구조, 전용 DSL 비교 | 모델별 또는 규모별 결과 이후 |

## Release Gates

- G201: 코덱 및 비교 실험 설계 승인
- G202: 의미 동등성 및 음성 코퍼스 통과 (SC-201, SC-202)
- G203: 범위 및 충돌 보호, 독립 회귀 확인 (SC-203)
- G204: 모델별 비교 실험 기록과 회귀 검증 (SC-204, SC-205)
- G205: AI용 기본 문법과 향후 개발 범위의 독립 승인

실험 도구와 코덱의 실제 실행 결과는 현재 존재하지 않습니다. 비교 실험을 실행하지 못하면 미완료로 기록하고 기본 문법의 확정을 유보합니다.
