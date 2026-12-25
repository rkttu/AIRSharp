# CLI Contract Extension (proposed)

기존 [001 CLI 계약](../../001-air-core/contracts/cli.md)은 변경하지 않습니다. 새 명령은 구현 예정입니다.

```sh
air transcode input.air.sexp --from sexpr-role-v1 --to json-object-v1 --out candidate.air.json --json
air transcode candidate.air.json --from json-object-v1 --to air-dsl-v1 --out candidate.air --json
air inspect candidate.air.json --format json-object-v1 --function add --node sum --json
air patch base.air.json --patch replace-node.json --contract approved.contract.json --approved-sha256 SHA256 --expected-base-sha256 SHA256 --allow-node add:sum --out candidate.air.json --json
```

- transcode: 공통 구조와 타입 검증을 거칩니다. JSON 객체 출력은 언제나 정규 JSON입니다. 승인 계약에 관한 권한 또는 배포 가능성을 부여하지 않습니다. 출력이 기존에 존재하면 실패합니다.
- inspect: 정규 표현의 모듈 해시와 선택한 함수 및 노드의 구조, 서브트리 해시를 반환합니다. 읽기 전용입니다. 입력 형식별 오류 위치를 구조화합니다.
- patch: [패치 계약](patch.md)에 따릅니다. 기대 기준 해시와 허용 노드는 신뢰 하네스가 설정합니다. 값이 누락되거나 일치하지 않으면 거부합니다. 요청 봉투는 JSON으로 한정하고 생성한 후보는 정규 JSON입니다.
- 정책 및 인수 코퍼스 승인에는 001 CLI를 사용합니다. 새로운 CLI는 검증 성공과 독립 수용을 구분합니다.

종료 상태는 001과 일치합니다. AIR2101, AIR2202는 2, 정책·버전 충돌 AIR2201/AIR2203은 3, AIR2102/AIR2204는 4입니다. 인수 회귀는 5입니다.

실험 도구는 별도의 테스트 실행기를 구성합니다. 모델 자격 증명 자체는 CLI 입력이나 영수증에 저장하지 않습니다.
