# Seed representations and patches

여섯 표면 프로필은 001의 동일한 Add, Choose, Less 모델을 보존합니다. 각 입력의 원시 해시 및 기대 정규 SHA-256, 바이트 크기, 패치 기대 결과는 expected-results.json에 있습니다. 원시 해시는 fixture 파일의 말미 LF를 포함하되 바이트 비교 수치는 제외합니다.

| Profile | Seed | Negative example |
| --- | --- | --- |
| A | sample.air.json | invalid-duplicate.air.json |
| B | sample.tuple.json | invalid-arity.tuple.json |
| C | sample.air.yaml | invalid-anchor.air.yaml |
| D1 | sample.air.sexp | invalid-arity.sexp |
| D2 | sample.role.sexp | invalid-role.sexp |
| E | sample.air | invalid-terminator.air |

sample.air.json은 정규 모델의 기준 미승인 fixture이며 문서 말미 LF는 정규화 과정에서 제거됩니다. 각 음성 샘플은 해당 프로필의 파서 또는 의미 검증에서 거부할 의도로 작성했습니다.

패치 샘플은 신뢰 하네스에서 sample.air.json의 기대 기준 버전, 수정 허용 노드 add:sum 및 001의 승인 계약을 제공한다고 가정합니다.

- patch-swap-add.json: 덧셈의 피연산자 순서를 교체합니다. 정적 검증과 001 코퍼스에 대한 독립 인수 검증이 성공할 것으로 예상합니다.
- patch-drift.json: Add의 구현을 sub로 바꿉니다. 정적 타입 및 허용 실패는 일치하나 기대값을 위반합니다. 하네스는 수용을 거부합니다.
- patch-stale.json 및 patch-stale-subtree.json: 기준 또는 서브트리 해시 충돌.
- patch-forbidden.json: 보호 시그니처 수정을 시도하는 미지원 필드.
- patch-wrong-node.json: 대상 노드 ID를 변경하는 교체.
- patch-invalid-type.json: i32 함수를 bool 표현식으로 교체.

해시와 기대값은 명세 초안의 seed 데이터입니다. 실제 AIR# 코드 또는 CLI 실행 증거가 아닙니다. 도구 구현 후 독립 코퍼스의 확대 및 소유자 승인을 거쳐야 합니다.
