# Implementation Plan: AIR# Core v0.1

**Branch**: `001-air-core` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)

## Summary

제한된 순수 함수 IR과 승인 계약을 먼저 구현합니다. 의미 모델은 직렬화와 독립적으로 유지하고 JSON 코덱은 기준 구현으로 분리합니다. 기능 002에서 다른 코덱이 이 모델을 재사용합니다. 독립 의미 실행기를 기준으로 동일한 공개 API를 제공하는 C# 및 CIL 백엔드를 구현하고 교차 실행 결과를 비교합니다. CIL 직접 생성이 AI에게 저수준 명령 작성을 요구하지 않도록 두 백엔드의 입력을 동일한 검증 IR로 한정합니다.

## Technical Context

**Language/Version**: C# / .NET 10 (SDK 버전을 구현 시 global.json에 고정)  
**Primary Dependencies**: System.Text.Json, System.Reflection.Emit.PersistedAssemblyBuilder, System.Reflection.Metadata, Roslyn 또는 고정 SDK, dotnet-ilverify, xUnit  
**Storage**: UTF-8 JSON 문서 및 로컬 산출물, DB 없음  
**Testing**: xUnit, 자체 참조 평가기, 고정 시드 차분 테스트, 독립 인수 코퍼스  
**Target Platform**: macOS arm64, Linux x64. Windows x64 후속 호환 시험  
**Project Type**: CLI + 재사용 가능한 .NET 라이브러리  
**Constraints**: 외부 효과 없는 표현식, 폐쇄형 모듈, 재귀 및 반복문 없음. 검증기와 승인 데이터 보호. 제한 실행 환경에서만 생성 코드 실행  
**Performance Goals**: 256 KiB 입력을 수용하고 작은 샘플의 검사/빌드 시간을 수집합니다. SLA는 실측 이전 확정하지 않습니다.  
**Scale/Scope**: 64개 함수, 함수별 최대 16개 인자, 노드·깊이 한도는 data-model.md 참조

## Constitution Check

| 원칙 | 구현 대응 |
| --- | --- |
| I. 의도와 구현 분리 | 승인 해시를 신뢰하는 외부 입력으로 전달. 후보와 계약 저장 경로 분리 |
| II. 구조화 및 결정론 | 제한 DSL, 정규화, 고정 도구, 백엔드 동일 입력 |
| III. 실패 폐쇄 | 파싱부터 게시까지 단계별 실패 상태, 임시 디렉터리 |
| IV. .NET 상호 운용 | 공개된 .NET API, ILVerify, 공개 API/참조 검사 |
| V. 독립 검증 | 참조 실행기 및 고정 코퍼스, 독립 판정 |
| VI. 작은 실험 | 순수 함수부터 시작, 외부 효과와 범용성 제외 |
| VII. 추적 | 입력/계약/출력 해시, 도구 버전, 검증 결과 |

설계상 위반은 발견하지 않았습니다. 실제 구현 및 권한 분리는 검증 전입니다. 구현 전에 프로젝트 소유자의 승인 상태를 확인합니다.

## Project Structure

### Documentation

```text
.specify/memory/constitution.md
specs/001-air-core/
  spec.md
  plan.md
  research.md
  data-model.md
  contracts/
    air-core.schema.json
    approved-contract.schema.json
    cli.md
  fixtures/
  quickstart.md
  tasks.md
  checklists/requirements.md
```

### Planned Source Code

```text
AIRSharp.sln
global.json
Directory.Build.props
src/
  AIRSharp.Core/                    # 형식 독립적인 IR 및 정규 모델
  AIRSharp.Encoding.Json/           # 기준 코덱 및 정규 저장
  AIRSharp.Validation/              # 구조·타입·계약·호출 그래프
  AIRSharp.Interpreter/             # 독립 의미 실행기
  AIRSharp.Backend.CSharp/          # 안전한 코드 생성
  AIRSharp.Backend.Cil/             # 직접 IL 생성
  AIRSharp.Verification/            # 공개 API, 참조, ILVerify 검사
  AIRSharp.Cli/                    # air 도구
tests/
  AIRSharp.UnitTests/
  AIRSharp.ConformanceTests/
  AIRSharp.IntegrationTests/
  AIRSharp.AcceptanceTests/
```

**Structure Decision**: 백엔드는 검증이 성공한 불변 IR 모델만 입력받습니다. 어떤 표면 문법의 원본도 직접 해석하거나 생성한 C#을 CIL 백엔드에 입력하지 않습니다. 테스트 프로젝트는 실행 피드백을 정규화해서 독립 판정기로 넘깁니다.

## Implementation Approach

1. **입력 및 정책 검증**: 중복 속성 자체 검사, 엄격한 문법 검사, ID/타입/그래프 검증, 신뢰 기대 해시 일치 확인. 파일 및 입력 자원 한도를 적용합니다. 구조 검증이 성공한 후보만 의미 분석 대상으로 삼습니다.
2. **정규 IR 및 참조 실행기**: 불변 모델, 정규화된 ASCII JSON 바이트와 해시. 참조 실행기는 검사 산술과 지연 분기를 독립적으로 구현합니다. 호출 그래프에 따라 유한 호출을 처리하지만 DAG도 계산량 폭증을 일으킬 수 있으므로 연산 수/시간 한도를 적용합니다.
3. **C# 백엔드**: 검증된 표현식을 안전한 소스 생성으로 변환합니다. `checked` 산술 및 조건 연산자를 사용합니다. 식별자를 임의 소스에 삽입하지 않고 검증된 이름과 생성 이름을 사용합니다. 고정 SDK, 신뢰된 타깃 파일, 패키지 다운로드를 요구하지 않는 빌드 템플릿을 사용합니다.
4. **CIL 백엔드**: `PersistedAssemblyBuilder`로 타입과 메서드 시그니처를 먼저 정의한 후 본문을 직접 생성합니다. i32 checked 연산은 signed overflow opcode를 사용하고 조건 분기는 분기 레이블을 사용합니다. 함수 호출은 검증된 내부 메서드만 대상으로 합니다. `System.Reflection.Metadata`를 이용하여 산출물을 로드하지 않고 검사합니다. ILVerify에는 고정한 타깃 참조 어셈블리 집합을 제공합니다.
5. **검증 및 게시**: 공개 API와 참조 대상, 메서드 본문에 대한 허용 목록, ILVerify 결과를 확인합니다. C# 백엔드도 생성 어셈블리의 API/참조 및 IL을 검증합니다. 전체 게이트가 성공할 때만 임시 결과를 신규 빌드 디렉터리로 게시합니다. 이미 존재하는 빌드 디렉터리는 거부하며 실패 시 보존합니다.
6. **독립 실행 및 비교**: 권한이 제한된 실행 환경을 준비한 후 승인된 코퍼스로 각 어셈블리를 호출합니다. `OverflowException`을 `overflow`로 정규화합니다. 프로세스, 메모리, 시간 제한과 네트워크 차단이 확인되지 않으면 실행 단계는 미수용으로 기록합니다.
7. **의미 변경 검토**: 정규 본문 해시와 서명을 함수 ID별로 비교합니다. 변경으로부터 새 업무 의미를 추론하지는 않습니다.
8. **실험 및 확장 판단**: 동일한 과제와 코퍼스를 사용한 C# 텍스트 생성 및 AIR IR 생성 실험을 실시합니다. 실험 조건과 데이터셋을 기록하며 결과로 후속 기능을 조정합니다.

## Trust and Failure Model

- 신뢰 대상: 고정 SDK, AIR 검증기/백엔드, 승인 정책 기대 해시, 하네스, 격리 실행기 및 독립 코퍼스.
- 비신뢰 대상: 모델의 모든 IR, 자유 형식 문자열, 후보 원본 및 이전 빌드 출력. 생성 후보는 계약 해시를 스스로 승인하지 못합니다.
- 권한 분리: CI 정책 원본을 구현 작업 공간 밖에 두거나 읽기 전용으로 전달합니다. 외부 승인 기록을 수정할 권한을 구현 에이전트에게 제공하지 않는 배포 구성으로 검증합니다.
- 정적 검사 실패 HELPER나 ILVerify 종료 오류를 성공으로 처리하지 않습니다. 도구의 크래시 또는 타임아웃을 `tool-error`로 구분합니다.
- IR 제한과 정적 검사는 OS 보안 경계를 대체하지 않습니다. 실행 환경을 검증하지 못하면 conformance 미완료입니다.

## Decision / Complexity Tracking

| 결정 | 이유 | 재검토 시점 |
| --- | --- | --- |
| JSON 기준 코덱 + 형식 독립 표현식 트리 | 첫 실험에서 파서 부담 감소 | 기능 002에서 코덱 비교, SSA/그래프는 별도 검토 |
| 참조 실행기 선행 | 두 백엔드가 동일 버그를 공유할 위험 감소 | 범위 확장 시 의미 규칙 독립 검증 강화 |
| 두 백엔드 | 직접 CIL 생성의 증분 가치 검증 | 측정 후 제품 백엔드 결정 |
| 순수 함수 한정 | 효과 검증과 실제 샌드박스의 복잡도 분리 | 다음 기능에서 Typed Effects 도입 |
| 보호된 승인 계약 | AI가 자기 검증 범위를 변경하는 경로 차단 | 정책 브로커 별도 기능 |

## Validation and Release Gates

- G1 승인: 헌법 및 명세 승인
- G2 검증: SC-001 충족
- G3 백엔드: SC-002, SC-003 충족
- G4 재현: SC-004 충족
- G5 실험: SC-005 기록. 우위 가설은 실측에 따라 유지 또는 수정
- G6 수용: 독립 승인자가 결과와 미해결 결함을 검토

승인 전까지는 명세 패키지입니다. 구현 또는 성능 측정을 완료했다는 뜻이 아닙니다.
