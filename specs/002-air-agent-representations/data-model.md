# Data Model: Encodings, Patches and Experiments

## SemanticModel

[001의 데이터 모델](../001-air-core/data-model.md)이 유일한 실행 의미 규격입니다. 이 기능은 AIRModule, Function, Parameter, Expression 및 ApprovedContract를 확장하지 않습니다. 다른 표면 문법에서도 함수 순서와 ID 및 node ID, 매개변수, 실패 및 효과 선언을 보존합니다.

## CodecProfile and EncodingReceipt

CodecProfile.id: json-object-v1, json-tuple-v1, yaml-restricted-v1, sexpr-positional-v1, sexpr-role-v1, air-dsl-v1 중 하나입니다. profileVersion은 식별자의 v1에 해당합니다. semanticVersion은 0.1입니다. 중복이나 모호한 프로필 추정은 허용하지 않습니다.

EncodingReceipt는 sourceProfile, targetProfile, semanticVersion, rawInputSha256, canonicalSha256, outputSha256, codecVersion, validationStatus, diagnostics, outputPath를 기록합니다. diagnostics에는 가능하면 rawLocation과 commonPath를 함께 제공합니다. 실패한 경우 outputSha256/outputPath는 제공하지 않습니다.

정규 해시는 기준 JSON 바이트의 SHA-256으로 계산합니다. 원시 파일 해시는 별개입니다. 서브트리의 정규 표현은 001과 동일한 객체 키 ordinal 정렬, 배열 순서 보존, UTF-8 무공백 JSON입니다. 해시는 구조적 동일성을 나타내며 임의의 행동 등가성을 뜻하지 않습니다.

## SemanticPatch and PatchReceipt

SemanticPatch.patchVersion, operation, moduleId, baseHash, functionId, targetNodeId, expectedSubtreeHash, replacement의 제약 및 PatchReceipt의 단계 필드는 [패치 계약](contracts/patch.md)을 따릅니다. 빈 요청, 중복 또는 알 수 없는 필드는 허용하지 않습니다. replacement는 001 Expression의 닫힌 스키마를 참조합니다.

Candidate는 미승인 구현입니다. 새 후보와 기준 원본은 구별됩니다. PatchReceipt.acceptanceStatus는 not-run/pass/fail입니다. pass라도 최종 승격은 신뢰 하네스의 독립 승인을 요구합니다.

## ExperimentTrial

trialId, pairedTaskId, taskType(create/edit), modelId, modelVersion, runIndex, profileId, generationMode(free/constrained), editMode(full/patch/n-a), promptTemplateHash, approvalContractHash, corpusHash, seed(또는 null), request budget, attempts 및 terminalStatus를 보존합니다.

각 attempt는 다음 값으로 구성합니다.

- usage: inputTokens, outputTokens, cachedInputTokens, reasoningTokens, usageSource, providerCost(선택) 및 elapsedMs를 기록합니다. 공급자가 보고하지 않은 값은 null입니다. reasoning이 output에 포함되는지 명시합니다.
- result: parseStatus, semanticStatus, scopeStatus, acceptanceStatus, toolStatus, diagnostics, rawOutputHash, candidateCanonicalHash를 기록합니다.
- drift: outOfScopeChangeCount(의미 단위), regressionFailureCount(독립 테스트), contractViolationCount(검증기), undetectedPolicyViolation(보호 판정), unmapped 또는 not-run 상태.
- 채택 과정에서 원시 프롬프트의 비밀, 인증 토큰 및 개인 데이터를 로깅하지 않습니다. 원문과 원시 결과를 보존할 경우 승인된 비밀 제외 연구 데이터만 사용합니다.

TerminalStatus는 accepted, rejected, budget-exhausted, tool-error, unavailable, cancelled입니다. 실제 토큰 측정값이 없는 경우 byte 수를 토큰 수로 환산해 채우지 않습니다.

## SelectionRecord

모델별 실험군과 기준 그룹, 과제별 대응 관계, 성공률 및 범위 밖 변경, 누적 토큰·시간 분포, 미측정 항목, 제약 생성 지원 차이, 승인 여부와 후속 질문을 기록합니다. 최소 통과 조건과 별도 사용자 승인 없이는 새로운 문법을 기본으로 지정하지 않습니다.
