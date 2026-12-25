# Windows 견적서 앱과 두 화면 제작 흐름

2026년 12월 25일에 대화형과 Spec Kit 방식으로 작성한 한국어 견적 화면을 같은 AIRSharp 계산 모듈과 .NET 호스트에서 검증했습니다. Windows x64에서 두 방식의 실행 파일을 열 수 있습니다. [실행 파일, 예제와 인쇄 견적서](../../../samples/quote-app-study/README.md)

## 실제 AIR 계산과 발행본 보존

AIRSharp의 직접 CIL 백엔드에서 정책별 DLL을 생성했습니다. 각각 아홉 개 함수를 승인하고 ILVerify를 통과했습니다. 함수는 품목 금액과 합산, 등급별 할인율, 할인 분자 및 차감, 쿠폰, 배송비, 부가세 분자와 총액을 계산합니다. 호스트는 원 단위 절반 올림과 날짜 검증, 계산 HTTP API 및 로컬 저장을 담당합니다. 두 방식에 배포한 .NET 호스트와 정책별 DLL의 SHA-256이 같습니다. [정책 1 AIR 및 빌드](../../../artifacts/quote-app-009/pricing/v1/) [정책 2 AIR 및 빌드](../../../artifacts/quote-app-009/pricing/v2/) [해시 대조](results.json)

150,000원 예제에서 VIP 10%의 할인액은 15,000원이며 쿠폰 3,000원, 배송비 0원과 부가세 13,200원을 적용해 145,200원을 발행했습니다. VIP 15% 정책에서 할인액은 22,500원이고 부가세는 12,450원입니다. 발행본의 수정과 복제 및 신규 계산에 136,950원을 확인했습니다. 기존 발행본은 재시작 후에도 145,200원으로 읽었으며 저장 응답 전체가 변경 전과 일치했습니다. [대화형 정책 변경 결과](conversation-edit-qa.json) [Spec Kit 정책 변경 결과](speckit-edit-qa.json)

## 제작과 변경의 관측값

로그인한 Codex CLI의 GPT-6.2 Sol과 `low` 설정으로 네 개 임시 스레드를 사용했습니다. 대화형에는 업무 요청을, Spec Kit에는 고정 명세, 계획 및 작업을 제공했습니다. 공통 API와 DOM 계약은 같습니다. 변경 스레드에는 자기 방식에서 승인한 이전 HTML만 제공했습니다. 초기와 변경 모두 모델 응답 한 번으로 인수를 통과했습니다. 시간은 모델 세션과 최종 Edge 검사 시간을 분리해 측정했습니다. 캐시 입력은 입력의 일부이며 추론 토큰은 출력에 포함합니다. [실제 스레드와 사용량](results.json)

| 방식 | 단계 | 입력 토큰 | 캐시 입력 | 출력 토큰 | 모델 경과 초 | Edge 인수 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 대화형 | 초기 | 24,560 | 23,040 | 6,791 | 139.93 | 28/28 |
| 대화형 | 변경 | 31,140 | 0 | 6,679 | 137.24 | 28/28 |
| Spec Kit | 초기 | 25,504 | 23,040 | 7,309 | 151.36 | 28/28 |
| Spec Kit | 변경 | 32,922 | 23,040 | 7,301 | 150.02 | 28/28 |

이 사례에서 변경의 입력과 출력 합은 대화형 37,819토큰, Spec Kit 40,223토큰이었습니다. Spec Kit 방식의 변경 세션은 12.78초 더 걸렸고 캐시 사용량도 달랐습니다. 공통 AIR 정책과 .NET 호스트의 준비 시간은 방식별 작업에 귀속하지 않았습니다. 각 방식과 단계의 표본이 한 건이므로 일반적인 생산성 우위를 판단하기 어렵습니다. [대화형 원시 응답](../../../artifacts/quote-app-009/conversation/) [Spec Kit 원시 응답](../../../artifacts/quote-app-009/speckit/)

## 브라우저, 인쇄와 입력 경계 검증

Windows의 headless Edge로 API 오라클 8건, 잘못된 입력 6건, 품목 추가와 삭제, 부적합한 수량, 발행, 인쇄, 종료 및 재실행, 목록 복원, 복제와 수정, 새 초안 정책을 확인했습니다. 정책 1 및 정책 2 경로에서 두 방식 모두 28건씩 통과했습니다. 네 PDF를 실제 브라우저에서 출력한 뒤 한 페이지에 한국어와 날짜, 품목과 합계가 표시되는지 텍스트 추출과 렌더링으로 확인했습니다. 자동 검사는 개발자 도구를 사용했으며 물리 프린터는 사용하지 않았습니다. [대화형 화면](../../../artifacts/quote-app-009/conversation/policy-qa/revision-ui.png) [Spec Kit 화면](../../../artifacts/quote-app-009/speckit/policy-qa/revision-ui.png) [대화형 PDF 검사](conversation-pdf-review.json) [Spec Kit PDF 검사](speckit-pdf-review.json)

첫 검사는 정책 2의 금액과 할인율을 맞게 계산했고 오라클이 기대 정책 번호를 1로 적은 오류를 발견했습니다. 오류를 한 줄 정정하고 원래 후보를 재실행했습니다. 최종 공통 호스트에는 사용자가 CLI 없이 종료하고 다시 실행할 수 있도록 종료 버튼을 넣었습니다. [최초 오류가 남은 로그](../../../artifacts/quote-app-009/conversation/baseline-qa/result.json) [고정한 기준과 정정](../../../specs/009-quote-app-study/oracle.json)

## 로컬 재현 범위

Windows x64의 .NET 10 SDK 및 Edge, Node 26을 사용합니다. UI는 [대화형](../../../samples/quote-app-study/Ui/conversation/)과 [Spec Kit](../../../samples/quote-app-study/Ui/speckit/)에서 보존한 원본 HTML을 그대로 패키징할 수 있습니다. 새 모델 요청 없이 빌드할 때에는 각 방식과 단계 폴더의 `try-1/index.html` 위치에 보존한 HTML을 복사합니다. PDF 검증에는 프로젝트 산출물 안의 pypdfium2와 Pillow를 사용합니다. [인수 명세](../../../specs/009-quote-app-study/spec.md) [빌드 및 브라우저 검증 스크립트](../../../scripts/experiments/quote-app/)

```powershell
python -B scripts/experiments/quote-app/build.py artifacts/quote-009-new
# Use the saved policy1.html and policy2.html at quote-009-new/conversation/{new,edit}/try-1/index.html.
python -B scripts/experiments/quote-app/build.py artifacts/quote-009-new --mode conversation --phase new
python -B scripts/experiments/quote-app/build.py artifacts/quote-009-new --mode conversation --phase edit
node scripts/experiments/quote-app/browser-test.mjs artifacts/quote-009-new/apps/conversation/new artifacts/quote-009-new/apps/conversation/edit artifacts/quote-009-new/conversation/qa 2
```

공급자와 거래처 정보 및 가격 정책은 실증용입니다. 호스트는 로컬 저장 파일과 루프백 연결을 사용합니다. 다중 사용자 업무, 전자 세금계산서, 기업 배포 패키지와 원격 게시까지는 검증하지 않았습니다.
