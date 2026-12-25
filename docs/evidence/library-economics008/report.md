# 다섯 방식의 라이브러리 작성 및 변경 비용 실측

2026년 12월 25일에 기존 ChatGPT 로그인을 사용한 Codex 임시 세션을 호출해 주문 및 서비스 두 업무의 신규 작성과 정책 변경을 비교했습니다. 학습용 답안을 제공하지 않았고 기존 모델 응답을 사용하지 않았습니다. 보정 코호트는 51개 독립 스레드에서 격리 인수 사례 2,650건과 변경 불변 사례 1,025건의 일치를 관측했습니다. [가설과 중단 조건](../../../specs/008-library-economics/spec.md) [보정 실측 원장](annotated-summary.json)

## 버전 키 누락을 보존한 첫 코호트

첫 코호트의 스레드는 50개였습니다. A, B, E는 각각 신규 5/5와 변경 5/5를 최초 통과했습니다. C와 D의 신규 시도 20건은 모두 버전 키가 일치하지 않아 거부했습니다. 실제 키는 version 13건, airVersion 5건, 버전 키 미지정 2건이었습니다. 해당 군의 변경을 실행하지 않았습니다. 명세에서 키 안내 누락을 발견한 후 C와 D 안내에만 schemaVersion을 명시했고 나머지 방식도 답안 재사용 없이 다시 실행했습니다. [첫 원장](original-summary.json) [보정 사전 등록](../../../specs/008-library-economics/schema-annotation-amendment.md)

## 신규와 변경의 인수율 및 통과당 비용

표의 시간에는 실패와 재시도, 실제 빌드와 격리 인수 검증 시간이 포함됩니다. 달러 값은 API 표준 단가를 대입한 추정치입니다. [사용량과 가격 계산](../library-economics008-method.md)

| 방식 | 단계 | 최초 통과 | 최종 통과 | 호출 | 통과당 토큰 | 통과당 초 | 통과당 추정 USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A 직접 C# | 신규 | 5/5 | 5/5 | 5 | 23,808 | 31.15 | 0.00509 |
| A 직접 C# | 변경 | 5/5 | 5/5 | 5 | 24,007 | 33.08 | 0.00549 |
| B NuGet C# | 신규 | 5/5 | 5/5 | 5 | 23,869 | 30.98 | 0.00497 |
| B NuGet C# | 변경 | 5/5 | 5/5 | 5 | 24,036 | 33.63 | 0.00530 |
| C 직접 AIR JSON | 신규 | 4/5 | 5/5 | 6 | 32,458 | 87.27 | 0.03714 |
| C 직접 AIR JSON | 변경 | 5/5 | 5/5 | 5 | 28,367 | 70.76 | 0.03975 |
| D AIR 라이브러리 JSON | 신규 | 5/5 | 5/5 | 5 | 25,435 | 55.92 | 0.01914 |
| D AIR 라이브러리 JSON | 변경 | 5/5 | 5/5 | 5 | 26,820 | 55.06 | 0.02127 |
| E AIR 라이브러리 S-expression | 신규 | 5/5 | 5/5 | 5 | 23,926 | 27.55 | 0.00510 |
| E AIR 라이브러리 S-expression | 변경 | 5/5 | 5/5 | 5 | 24,049 | 28.62 | 0.01391 |

## NuGet과 AIR 라이브러리의 변동비 및 회수 조건

신규에서 E는 B에 비해 통과당 토큰 비용 추정치가 0.00013달러 증가했고 경과 시간은 3.44초 단축했습니다. 이 단가와 대기 인건비 제외 조건에서 E의 토큰 절감으로 회수 시점을 산출하지 못했습니다. 변경에서 E는 B에 비해 통과당 토큰 비용 추정치가 0.00861달러 증가했고 경과 시간은 5.00초 단축했습니다. 이 단가와 대기 인건비 제외 조건에서 E의 토큰 절감으로 회수 시점을 산출하지 못했습니다. 실패를 포함한 군별 토큰 분해와 실행 시간 범위, 캐시 단가 및 대기 인건비 0%, 25%, 100%별 손익분기는 원장에 기록했습니다. 준비 시간은 NuGet 제작 및 잠금에 5.74초, AIR 제작 및 양쪽 검증 묶음에 10.58초를 관측했습니다. 시간당 100달러에서 관측 시간의 25%만 인건비 절감으로 반영하고 추가 저작 시간을 0으로 두면 E의 손익분기점은 신규 6건과 변경 6건입니다. 실험 도구를 포함한 전체 준비 창은 524.4초였습니다. 라이브러리 저작에 투입한 인력 시간은 별도 배분하지 못해 0분, 15분, 60분 추가 준비를 가정한 민감도를 제시합니다. [보정 비용 및 실행 원장](annotated-summary.json)

## 실제 재사용과 추가 WebAssembly 타깃

B는 고정 버전 Company.Study.Credits 1.0.0을 실제 PackageReference로 컴파일하고 격리에서 로드 해시를 확인했습니다. E의 승인 AIR 라이브러리 결과만 시험용으로 0으로 바꾸니 원금 100,000원과 회원 입력의 합계가 격리 실행에서 88,000원에서 100,000원으로 바뀌었습니다. D와 E에 동일 라이브러리를 썼고 IL에 Credit 호출이 남았습니다. C 01-C은 53건, 0.99초, 추가 추론 0토큰입니다. D 01-D은 53건, 0.92초, 추가 추론 0토큰입니다. E 01-E은 53건, 0.66초, 추가 추론 0토큰입니다. C# 방식에서는 공통 AIR 변환 경로를 사용하지 않아 추가 타깃을 측정하지 않았습니다. [양쪽 라이브러리 검증](library-probe.json) [호출의 대조 실험](link-effect.json)

## 재현 조건과 한계

두 과제에서 각 방식은 다섯 번 배정받았습니다. 보정 전후를 합쳐 인수율을 계산하지 않았습니다. 이 크기의 표본에서는 모델 큐와 캐시 또는 실패 한 건의 영향을 받으므로 비용 우위를 다른 과제로 일반화하기 어렵습니다. 세션 ID는 서로 다르지만 서버의 가중치 스냅숏이나 계정 실제 청구액은 확인하지 못했습니다. E 변환기는 기능 002의 제품 코덱이 제공하려는 기능보다 좁고 D 및 E의 모듈 결합은 실험용입니다. [실험 코드](../../../scripts/experiments/library-economics/) [기능 002 명세](../../../specs/002-air-agent-representations/spec.md)

PowerShell에서 원본과 보정판을 재현할 때에는 007 완료 이후의 동일 Release 빌드와 기존 ChatGPT 로그인을 사용합니다. 보정판은 원본명의 실험 디렉터리에서 고정한 패키지와 오라클을 복사합니다. 기존 실행을 보존하려면 별도 체크아웃에 아래 새 산출물 경로를 준비합니다.

```powershell
python -B scripts/experiments/library-economics/run.py freeze artifacts/library-economics-008
python -B scripts/experiments/library-economics/run.py run artifacts/library-economics-008
python -B scripts/experiments/library-economics/run.py wasm artifacts/library-economics-008
python -B scripts/experiments/library-economics/annotated.py freeze artifacts/library-economics-008-annotated
python -B scripts/experiments/library-economics/annotated.py run artifacts/library-economics-008-annotated
python -B scripts/experiments/library-economics/annotated.py wasm artifacts/library-economics-008-annotated
python -B scripts/summarize-library-economics.py artifacts/library-economics-008-annotated artifacts/library-economics-008-annotated/summary.json
```

[첫 코호트 상세 로그](../../../artifacts/library-economics-008/) [보정 코호트 상세 로그](../../../artifacts/library-economics-008-annotated/)
