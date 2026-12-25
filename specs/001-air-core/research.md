# Research and Design Decisions

**Date**: 2026-12-25 | **Status**: Draft

## Decision 1: Typed expression IR before native IL

**Decision**: AIR# v0.1을 형식 독립적인 표현식 트리 및 JSON 기준 코덱으로 시작합니다. JSON은 정규 저장 기준으로 잠정 유지하되 AI 표면 문법의 확정은 [기능 002 비교 실험](../002-air-agent-representations/research.md) 이후로 미룹니다. 타입을 추론하고 외부 호출과 자유 형식 코드 삽입을 차단합니다.

**Rationale**: AI가 직접 CIL의 스택 상태, 메타데이터 토큰, 분기 오프셋을 계산할 필요를 없앱니다. CIL보다 고수준의 계약을 보존하면서 초기 구현 크기를 통제합니다.

**Alternatives considered**: 직접 ILAsm 텍스트 생성, C# AST 패치, SSA 또는 그래프 IR. 첫 번째는 고수준 제약이 손실될 수 있고 두 번째는 C# 의미에 종속됩니다. SSA는 복잡도 증가를 수반하므로 초기 측정 이후에 재검토합니다.

**Source**: [ECMA-335](https://ecma-international.org/publications-and-standards/standards/ecma-335/), [Roslyn compiler platform SDK](https://learn.microsoft.com/dotnet/csharp/roslyn-sdk/).

## Decision 2: Two backends and a reference interpreter

**Decision**: C# 소스 생성과 CIL 직접 생성 경로를 별개로 구성합니다. CIL 백엔드는 `PersistedAssemblyBuilder`로 .NET 어셈블리를 저장합니다.

**Rationale**: .NET 9부터 공개 API로 어셈블리를 저장할 수 있으며 .NET 10에서도 사용할 수 있습니다. 초기 실험에 독립적인 전체 PE 작성기를 구축할 이유가 없습니다. 의미 실행기와 백엔드를 분리하면 차분 검증이 가능합니다.

**Alternatives considered**: ILAsm 실행, 직접 System.Reflection.Metadata 기반 PE 작성, C# 단일 백엔드. 직접 PE 작성은 향후 결정론적인 바이너리 인코딩이 중요한 경우 검토합니다.

**Source**: [PersistedAssemblyBuilder](https://learn.microsoft.com/dotnet/api/system.reflection.emit.persistedassemblybuilder?view=net-10.0), [InstructionEncoder](https://learn.microsoft.com/dotnet/api/system.reflection.metadata.ecma335.instructionencoder).

## Decision 3: Verification is not isolation

**Decision**: ILVerify와 허용 API/명령 검사, 승인 계약, 독립 테스트, 별도의 제한된 실행 환경을 조합합니다.

**Rationale**: ILVerify는 ECMA-335 기반 검증 도구이며 업무 계약의 정당성을 증명하지 않습니다. AssemblyLoadContext는 권한 격리를 제공하지 않습니다. 승인 계약의 해시 비교도 외부에서 신뢰하는 기대값과 정책 보호가 있어야 유효합니다.

**Alternative considered**: 검증에 통과한 어셈블리를 현재 프로세스에 즉시 로드. 신뢰 경계가 없어 채택하지 않습니다.

**Source**: [ILVerify](https://github.com/dotnet/runtime/tree/main/src/coreclr/tools/ILVerify), [AssemblyLoadContext](https://learn.microsoft.com/dotnet/api/system.runtime.loader.assemblyloadcontext?view=net-10.0), [ILGenerator](https://learn.microsoft.com/dotnet/api/system.reflection.emit.ilgenerator?view=net-10.0).

## Decision 4: Pure functions before effects

**Decision**: v0.1에서는 효과 집합을 빈 배열로 강제하고 외부 I/O를 지원하지 않습니다. 외부 정책 파일과 내부 실패 추론을 먼저 검증합니다.

**Rationale**: Blood의 Typed Effects와 같이 서비스 의존성을 추적하는 모델은 중요한 후속 기능입니다. 그러나 추적과 실제 권한 부여는 별개입니다. 호스트 서비스 브로커와 호출 그래프의 효과 추론을 별도 명세로 분리합니다.

**Source**: [Blood effect guide](https://github.com/anomalyco/blood/blob/dev/docs/guide/effects.md).

## Decision 5: Spec Kit persistence

**Decision**: 승인 명세와 인수 기준을 유지하고 구현 후보를 별도로 변경합니다. 명세를 코드와 기계적으로 같게 수정하지 않습니다.

**Source**: [Spec Kit spec persistence](https://github.com/github/spec-kit/blob/main/docs/concepts/spec-persistence.md).

## Open design questions for later features

- 효과 집합의 추론, 서비스 타입, 권한 브로커의 표현 방식
- 계약 수식과 SMT solver 연동, 전제 및 정리 승인 방식
- 대규모 IR의 정규 그래프 표현, 안정적인 노드 ID 및 패치 충돌 해결
- 고수준 C# 타입 및 라이브러리의 호환 범위
- CLI/스키마 버전 및 이름의 공식 결정
- Native AOT, debug symbols, IL 최적화와 재현 가능 바이너리
- AIR 생성과 C# 직접 생성 사이의 측정 결과에 따른 후속 투자 판단

위 결정은 공개 기술 문서와 설계 검토를 기준으로 합니다. SDK 설치, 컴파일, ILVerify 및 벤치마크 실행은 수행하지 않았습니다.
