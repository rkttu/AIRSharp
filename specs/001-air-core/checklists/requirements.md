# Requirements Quality Checklist: AIR# Core v0.1

**Created**: 2026-12-25  
**Feature**: [spec.md](../spec.md)

## Document readiness

- [x] 설계 목표 및 가설, 범위 제외 항목 정의
- [x] 독립적으로 검사할 사용자 이야기 및 인수 시나리오 정의
- [x] FR-001~FR-016과 SC-001~SC-005 식별
- [x] 문법과 실행 의미, 정책 신뢰 경계, 실패 처리 정의
- [x] 인수 기준과 구현 작업 연결
- [x] JSON Schema와 양성/음성 seed fixture 구성
- [x] .NET 10 기반 기술 선택과 대안 기록
- [x] 현재 패키지가 구현체가 아님을 명시

## Owner decisions before implementation

- [ ] CHK001 AIR# 표시 이름, AIRSharp 식별자, AIR 약칭 의미 및 CLI/파일 확장자 승인
- [ ] CHK002 v0.1의 i32/bool 및 순수 함수 범위와 두 백엔드 승인
- [ ] CHK003 코드/계약/인수 코퍼스의 승인 주체 및 실제 권한 분리 방식 승인
- [ ] CHK004 타깃 OS 및 격리 실행 수단, 테스트 시간/리소스 한도 승인
- [ ] CHK005 확대 코퍼스와 보호된 기대 결과 승인
- [ ] CHK006 공식 라이선스, 외부 공개, 패키지 명명 정책 결정
- [ ] CHK007 Spec Kit 설치 버전에서 기능 선택 및 analyze 실행 확인

- [ ] CHK013 공통 의미 모델과 기준 정규 JSON의 분리 및 002 기능의 실험 승인

## Implementation acceptance (not started)

- [ ] CHK008 SC-001 검증 통과
- [ ] CHK009 SC-002 및 SC-003 백엔드/검증 결과 통과
- [ ] CHK010 SC-004 재현성과 변경 검토 통과
- [ ] CHK011 SC-005 비교 실험 결과 기록
- [ ] CHK012 미해결 결함 및 차기 범위의 독립 검토

체크한 항목은 문서 구성 여부입니다. 컴파일러나 보안 격리의 검증 성공을 의미하지 않습니다.
