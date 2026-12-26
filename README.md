# AIRSharp 최종 연구 보고서

2026년 12월 25일부터 26일까지 AIRSharp에서 후보 프로그램의 승인과 검증, 직접 CIL 및 WebAssembly 생성, 정책 변경의 비용을 실험했습니다. 연구는 AIR# 초안 v0.2에서 출발해 기능 001~017의 프로토타입과 실행 기록을 남겼습니다. 기능 002의 전체 코덱과 채택 비교는 명세 단계에 남아 있습니다. [초안 변경 기록](CHANGELOG.md), [프로젝트 헌법](.specify/memory/constitution.md)

제한된 AIR 코호트에서는 입력마다 다른 코드가 같은 바이너리로 수렴했습니다. 가장 짧거나 빠른 코드까지 입증하지는 못했습니다. Codex와 직접 API를 비교할 때 관측한 큰 토큰 차이도 두 언어를 같은 API에서 비교하자 나타나지 않았습니다. 업무 오답, 빌드 거부, 격리 시간 초과를 나눠 집계한 이유입니다. [바이너리 수렴 원장](docs/evidence/normalization007/results.json), [같은 API의 언어 비교 원장](docs/evidence/responses-language017/results.json)

## 후보 코드와 승인 경계

AIR는 Agent Intermediate Representation의 잠정 약칭입니다. 표시 이름은 AIR#, 저장소 이름은 AIRSharp, CLI 이름은 `air`입니다. 정규 저장에는 `.air.json`을 사용합니다. 모델이 제안한 후보는 타입과 구조, 호출 범위, 승인 계약을 통과한 뒤에만 백엔드에 전달합니다. 별도의 인수 코퍼스에서 참조 실행기와 생성물의 반환값 및 실패를 비교합니다. [코어 명세](specs/001-air-core/spec.md), [검증 경계](docs/CORE001-ACCEPTANCE.md)

순수 코어는 부호 있는 i32와 bool, checked 산술, 선택한 분기만 평가하는 조건식, 재귀 없는 내부 호출을 지원합니다. 기능 003은 NuGet과 로컬 DLL의 승인된 관리형 API 호출을 추가했습니다. WebAssembly 백엔드는 순수 코어를 대상으로 하며 외부 참조를 거부합니다. 패키지 초안의 v0.2와 코어 IR 0.1, 외부 참조 IR 0.2는 서로 다른 버전 표기입니다. 표면 문법의 기본 형식과 이름의 상표 및 패키지 등록 여부는 확정하지 않았습니다. [외부 참조 명세](specs/003-air-external-references/spec.md), [WebAssembly 명세](specs/006-wasm-backend/spec.md)

## 기능 001~017의 실제 수행 범위

| 기능 | 구현 및 실행 | 관측 결과와 범위 |
| --- | --- | --- |
| 001 코어 | 검증기, 참조 실행기, C#과 직접 CIL, 독립 인수 | 양성 22건, 음성 35건, 차분 148입력, 정규 IR과 C# 소스 3회 반복을 확인했습니다. 현행 인수에서는 로컬 모델 생성 비교를 제외했습니다. [인수 보고서](docs/CORE001-ACCEPTANCE.md) |
| 002 표현 | 객체 및 배열 JSON, 제한 YAML, 두 S-expression, DSL의 명세와 seed | 초안 작성 시 Python 검토 변환기로 여섯 프로필의 기준 해시를 대조했습니다. 전체 제품 코덱, 확대 인수, 형식 채택 실험은 미실행입니다. 후속 실험의 제한 변환기와 편집기는 별도 범위입니다. [fixture](specs/002-air-agent-representations/fixtures/README.md), [작업 상태](specs/002-air-agent-representations/tasks.md) |
| 003 외부 참조 | 잠금 NuGet과 로컬 DLL, 승인 API 및 파일 해시, 격리 호출 | 두 공급 방식과 세 실행 경로에서 양성 결과 30개를 확인했습니다. 음성 20건을 거부했습니다. [회귀 요약](docs/evidence/cil004/external-regression.json), [거부 증거](docs/evidence/external003/negative.json) |
| 004 결정적 CIL | 부호 조건과 분기 정규화, 콘텐츠 기반 PE 식별자 | 수수료 입력 40개를 직접 CIL의 메서드 바이트, MVID, 전체 DLL 각각 1종으로 방출했습니다. 같은 AIR를 독립적으로 20번 빌드한 대조군을 포함합니다. [재현 보고서](docs/CIL004-REPRODUCIBILITY.md) |
| 005 복합 주문 | 동일 문장 20회와 동치 재진술 20회의 원본 후보, 직접 CIL 및 변형 대조 | 원본과 정규 AIR는 각각 40종, IL과 DLL은 각각 17종이었습니다. 검증한 3,200입력에서 오라클과 일치했습니다. [평가 지표](specs/005-prompt-binary-reproducibility/metrics.md), [집계](docs/evidence/prompt-binary005/summary.json) |
| 006 Wasmtime | 결정적 WASM 빌드 및 제한 실행, 기존 후보 재생 | 복합 주문 40개와 수수료 40개를 추가 추론 없이 재생했습니다. 주문은 WASM 17종, 수수료는 1종이었고 각각 3,200입력과 320입력이 일치했습니다. [집계](docs/evidence/wasm006/summary.json), [재생기](scripts/replay-wasm-study.py) |
| 007 공통 정준화 | 상수 결정식과 checked affine 구간의 정준화 | 복합 주문 40개에서 CIL과 WASM의 명령 및 바이너리 종류가 각각 17→3→1로 줄었습니다. 원본 40개, 오라클, 반례를 보존했습니다. [단계별 보고서](docs/evidence/normalization007/report.md) |
| 008 라이브러리 | 직접 작성과 라이브러리 사용을 포함한 다섯 경로 | 초회 JSON 두 방식의 신규 시도 20건은 버전 키 문제로 거부했습니다. 안내를 보정한 별도 코호트는 격리 인수 2,650건을 확인했습니다. [비교 보고서](docs/evidence/library-economics008/report.md) |
| 009 견적서 앱 | 대화형 및 Spec Kit UI, 공통 AIR 계산과 .NET 호스트 | 두 화면에서 발행, 복제, 재시작, PDF를 검증했습니다. 정책을 바꾼 뒤에도 기발행 견적 145,200원이 유지됐습니다. [앱 샘플](samples/quote-app-study/README.md), [검증 보고서](docs/evidence/quote-app009/report.md) |
| 010 상수 편집 | 승인한 이름, 기존 값, 소스 해시에 결합한 정책 편집 | 같은 과제의 신규와 변경에서 각 비교 방식이 최초 6/6을 통과했습니다. 변경 비용은 개선 조건의 동일 캐시 비교에서 낮아졌고 신규에서는 높아졌습니다. [감사 및 비용](docs/evidence/policy-economics010/report.md) |
| 011 구조 편집 | 식, 조건, 분기, 함수, 의존성 및 계약을 편집하는 승인 도구 | QuoteDesk 두 화면에 순차 변경을 적용했습니다. 누적 94,299.75→94,371토큰과 44.50→45.97초를 관측했습니다. [편집 검증과 비용](docs/evidence/structured-maintenance011/report.md) |
| 012 검색과 저장소 크기 | 저장소를 1배, 10배, 100배로 확대하고 변경 대상은 고정 | 최초 코호트는 21/27 최종 통과했습니다. 계약 ID 안내를 고친 별도 실행은 27/27 최초 통과했습니다. 검색 범위를 제한하니 규모에 따른 토큰 차이는 작았습니다. [규모 비교](docs/evidence/maintenance-scale012/report.md) |
| 013 변경 파급 | 프로젝트를 고정하고 변경할 소비자를 1, 10, 100개로 확대 | 27/27 최초 통과했습니다. 직접 변경과 간접 결과, 기발행 보존을 확인했습니다. 100개 변경에서 AIR 두 방식의 작업 시간이 짧았고 인덱스만의 공통 비용 우위는 확인하지 못했습니다. [파급 검증](docs/evidence/maintenance-fanout013/report.md) |
| 014 최소 추론 | 범용 검색과 전용 추론, 정책 ID의 호스트 결합 | 초기 전용 10개군은 최종 0/3이었습니다. 정책 ID를 호스트가 결합한 별도 코호트는 최초 8/9, 최종 9/9였고 기발행 금액을 바꾼 최초 응답 한 건을 보존했습니다. [전용 추론 비교](docs/evidence/air-inference014/report.md) |
| 015 일괄 및 연속 변경 | 스키마, 접두부, 일괄 적용, 이어가기와 공식 API | 로그인 Codex 본 실험은 최종 26/30이었습니다. 후속 직접 API 비교는 최초 9/12, 최종 11/12였고, 범위 계약을 보완한 본 비교는 최초 12/12였습니다. [Codex 실험](docs/evidence/air-amortization015/report.md), [직접 API 재시험](docs/evidence/air-amortization015/direct-scope-retest-report.md) |
| 016 다중 도메인 | 재고, 승인, SLA의 12개 과제를 규모 3종과 반복 2회로 배정 | 72쌍에서 Codex와 직접 AIR API를 비교했습니다. 공동 최종 통과 68쌍 모두에서 직접 API의 토큰이 적었습니다. [원장 및 실패](docs/evidence/cross-domain016/report.md) |
| 017 동일 API | 같은 과제를 GPT-6.2 Sol low와 공식 Responses API에서 C# 및 AIR로 새로 실행 | 공동 최종 통과 44쌍에서 C#이 37쌍, AIR가 7쌍에서 토큰을 덜 사용했습니다. [원장 및 실패](docs/evidence/responses-language017/report.md) |

## 바이너리 수렴과 직접 CIL 가설

같은 입력을 여러 번 빌드해 바이트가 일치하는지를 먼저 확인했습니다. 기능 004의 콘텐츠 기반 MVID와 PE 스탬프는 같은 방출 내용을 재현하는 데 쓰입니다. 기능 007에서는 서로 다른 문장과 후보가 동일한 실행 의미를 가질 때 같은 내부 표현으로 정리할 수 있는지 검사했습니다. 복합 주문의 네 가지 산출물 지표에서 일치 쌍은 기준선 69/780, 상수 결정식 정준화 후 539/780, affine 정준화 후 780/780이었습니다. 산출물 종류는 최종 1개였고 원본 정규 JSON은 40종을 유지했습니다. [결정적 PE](docs/CIL004-REPRODUCIBILITY.md), [단계별 정준화](docs/evidence/normalization007/report.md)

이 연구의 표현 감소율은 `1 − 고유 산출물 수 / 고유 원본 AIR 수`입니다. 40종에서 17종으로 줄면 57.5%, 1종으로 줄면 97.5%입니다. 쌍별 일치율은 같은 값을 갖는 쌍의 수를 전체 쌍의 수로 나눈 값입니다. 반환값과 실패가 일치한 유한 표본은 특정 입력의 동작을 확인합니다. 정준화가 다루는 affine 구간에는 변수 수와 분할 한도가 있으며 호출, 비선형 곱 또는 오버플로를 안전하게 판정할 수 없는 변환은 보류합니다. 임의 AIR에 대한 전역 동치와 일반 합류성은 남은 연구 범위입니다. [계산 지표](specs/005-prompt-binary-reproducibility/metrics.md), [경계 및 반례](docs/evidence/normalization007/boundaries.json)

직접 CIL은 제한된 IR에서 방출 명령과 PE 메타데이터를 직접 관리할 수 있음을 보여 줬습니다. 검증은 계속해서 ILVerify, 승인 계약과 격리 실행을 사용합니다. 이 실험은 최단 명령열, 최소 바이너리 크기, Roslyn보다 낮은 빌드 비용이나 JIT 이후 실행 속도의 우위를 측정하지 않았습니다. 최적성을 주장하려면 목적 함수와 대상 환경을 먼저 정하고 더 짧거나 빠른 후보와 비교하거나 그 후보가 존재할 수 없음을 보여야 합니다. 기능 017에서 Roslyn이 생성한 `and`를 공통 IL 허용 목록이 거부한 사례는 검증 정책과 백엔드 사이의 호환 문제로 기록했습니다. 같은 응답을 Debug 방출로 바꿔도 3건 모두 거부했습니다. [직접 CIL 방출기](src/AIRSharp.Backend.Cil/CilImage.cs), [어셈블리 검증기](src/AIRSharp.Verification/AssemblyVerifier.cs), [Debug 진단](docs/evidence/responses-language017/verification.json)

## 토큰과 비용의 검산

각 시행의 비용은 `일반 입력 = 전체 입력 − 캐시 읽기 − 캐시 쓰기`로 나눠 계산했습니다. 백만 토큰당 USD 2.00, 0.10, 2.50, 10.00을 각각 일반 입력, 캐시 읽기, 30분 캐시 쓰기, 전체 출력에 곱했습니다. 추론 토큰은 전체 출력에 포함합니다. 통과당 토큰과 비용은 실패와 재시도를 포함한 총량을 최종 통과 건수로 나눴습니다. 통과 건수가 0이면 통과당 값은 미정의입니다. 캐시 시나리오는 같은 단가를 적용한 비교이며 계정 청구 내역은 확인하지 않았습니다. [실험 요율과 범위](docs/evidence/library-economics008-method.md), [017 비용 집계](scripts/experiments/responses-language/measure017.py)

기능 008의 변경비는 NuGet B에서 `($2 × 4,352 + $0.10 × 115,200 + $10 × 629) / 1,000,000 / 5 = $0.0053028`, AIR 라이브러리 E에서 `($2 × 27,565 + $0.10 × 92,160 + $10 × 520) / 1,000,000 / 5 = $0.0139092`였습니다. 관측 비율 E/B는 2.623배입니다. E의 한 시도에서 빠진 캐시 읽기 23,040토큰은 5건 평균에 $0.0087552를 더했습니다. 캐시를 같은 양으로 환산하면 비율은 0.972배이며, 실제 미적중 원인은 원장에서 확인하지 못했습니다. [원장 항목 감사](docs/evidence/policy-economics010/audit.md)

| 실험 및 경로 | 최초 / 최종 통과 | 전체 토큰 / 최종 통과당 | 관측 캐시 기준 통과당 추정 USD |
| --- | ---: | ---: | ---: |
| 016 로그인 Codex로 AIR | 70/72 / 71/72 | 1,791,586 / 25,234 | 0.030471 |
| 016 직접 API로 AIR | 63/72 / 69/72 | 70,697 / 1,025 | 0.003718 |
| 017 직접 API로 C# | 55/72 / 59/72 | 60,818 / 1,031 | 0.003710 |
| 017 직접 API로 AIR | 50/72 / 55/72 | 62,047 / 1,128 | 0.004380 |

016에서 직접 API는 Codex 대비 통과당 토큰을 95.94% 적게 사용했습니다. 017에서는 C#의 통과당 토큰이 AIR보다 8.63% 적었습니다. 공동 최종 통과에서 C# 토큰 수에서 AIR 토큰 수를 뺀 값의 중앙값은 −13개였습니다. 016에는 호스트 지침과 호출 환경 차이가 들어 있고 017에는 언어별 프롬프트와 백엔드 차이가 남습니다. 두 실험의 차이에서 언어나 에이전트 하나의 효과만 추정할 수 없습니다. 017에서도 승인 도메인과 10개 소비자 규모에서는 AIR가 통과당 토큰을 덜 사용했습니다. [016 원장](docs/evidence/cross-domain016/results.json), [017 짝별 분포와 규모별 원장](docs/evidence/responses-language017/results.json)

직접 생성 추정액은 015 본실험과 재시험 $0.139438, 016 $0.256530, 017 $0.459834를 합쳐 $0.855802입니다. 이 값은 Codex에 API 요율을 대입한 비교비와 합산하지 않습니다. 토큰 카운터까지 고려한 누적 발송 예약은 $11.29200, 사전 최악 상한은 $14.62080이었습니다. 승인 한도는 $15였습니다. [015 요청 한도](docs/evidence/air-amortization015/direct-scope-retest-protocol.json), [017 발송 집계](docs/evidence/responses-language017/results.json), [017 사전 등록](docs/evidence/responses-language017/preregister.json)

## 오류가 발생한 경계와 해석

001의 원시 응답에서는 코드 블록이 거부 원인이었고, 구분자를 제거한 별도 진단에서는 AIR 필수 속성 누락을 확인했습니다. 그 뒤에도 008의 JSON 버전 키 불일치, 012의 검색 ID 혼동, 015의 빈 소비자 목록으로 실패했습니다. 016에서는 출력 한도로 잘린 응답과 오버플로를 일반 값으로 돌려준 응답이 각각 한 번 관측됐습니다. 017에서는 양쪽 재고 정책이 활성 조건을 누락해 기대값 18 대신 15를 반환했고, AIR 승인 규칙이 기발행 상태 1을 2로 바꾼 사례도 있었습니다. 재추론 결과와 최초 실패는 각각 기록했습니다. [초기 후보 검증](docs/CORE001-ACCEPTANCE.md), [범위 지시 보완](docs/evidence/air-amortization015/direct-scope-retest-report.md), [017 오답과 빌드 실패](docs/evidence/responses-language017/report.md)

016의 최종 실패 4건은 공식 점수에 남겼습니다. 당시 systemd 저널에 시간 초과가 있었으나 시행별 단위 ID가 없어 개별 연결을 확인하지 못했습니다. 017에서는 1,078개 격리 단위의 ID를 남겨 2초 한도를 초과한 100개 실행을 확인했습니다. 같은 입력과 DLL의 재실행까지 거친 뒤 최종 남은 실패는 C#이 업무 오답 6건과 격리 7건, AIR가 업무 오답 7건과 격리 10건이었습니다. 생성, 의미, 빌드와 격리 오류를 분리해도 공식 인수율의 분모는 배정된 시행 수를 사용합니다. [016 사후 재검증](docs/evidence/cross-domain016/posthoc.json), [017 격리 진단](docs/evidence/responses-language017/report.md)

## 로컬 재현과 명세 계보

코어 검증은 .NET SDK 10.0.405 및 ILVerify 10.0.16을 고정합니다. 실험의 기준 환경은 Windows x64이며 WSL Ubuntu의 .NET 10.0.15, systemd 및 bubblewrap에서 생성 DLL을 격리 실행했습니다. PowerShell에서 다음 절차로 설치한 도구, 회귀 및 보관한 코어 증거를 확인할 수 있습니다. [SDK 설정](global.json), [도구 버전](dotnet-tools.json), [격리 환경과 전체 코어 절차](docs/CORE001-ACCEPTANCE.md)

```powershell
dotnet tool restore --configfile NuGet.Config
dotnet restore AIRSharp.sln --locked-mode
dotnet build AIRSharp.sln -c Release --no-restore
$env:AIRSHARP_ISOLATION = 'wsl-ubuntu'
dotnet test AIRSharp.sln -c Release --no-build
python -B tests/acceptance/audit_evidence.py
```

- [코어 인수 절차](docs/CORE001-ACCEPTANCE.md)에서 고정 양성, 음성, 차분 코퍼스 및 반복 빌드를 실행합니다. [승인 입력 해시](tests/acceptance/corpus-lock.json)
- [직접 CIL](docs/CIL004-REPRODUCIBILITY.md), [Wasmtime 재생기](scripts/replay-wasm-study.py), [공통 정준화](docs/evidence/normalization007/report.md)의 재현 명령은 보존한 AIR를 사용합니다. 원본 실험에서 생성한 로컬 자료가 필요한 단계는 각 문서에 명시했습니다.
- [016 재현](specs/016-cross-domain-air-validation/quickstart.md) 및 [017 재현](specs/017-responses-language-comparison/quickstart.md)에서 입력 해시, 저장한 응답, 실제 빌드와 격리를 확인합니다. Git은 요약 원장과 증거 SHA-256을 추적합니다. `artifacts/`의 전체 로컬 실행 자료가 필요한 재생은 해당 자료가 있는 환경에서 진행합니다. [추적 제외 경로](.gitignore)
- [견적서 앱 샘플](samples/quote-app-study/README.md)과 [정책 편집](specs/010-air-policy-edit/quickstart.md), [구조 편집](specs/011-structured-air-maintenance/quickstart.md)은 기존 응답과 정책 파일을 재사용합니다.

초안 패키지를 새 저장소에 적용할 때에는 [GitHub Spec Kit](https://github.com/github/spec-kit)에서 지원 에이전트를 선택해 초기화하고 공통 스크립트와 에이전트 설정을 유지합니다. 프로젝트 헌법과 [001](specs/001-air-core/spec.md), [002](specs/002-air-agent-representations/spec.md)의 명세 디렉터리를 기존 파일과 비교한 뒤 복사합니다. 기능 선택기를 001부터 맞추고 소유자의 승인 상태를 확인한 뒤 `speckit.clarify`, `speckit.plan`, `speckit.tasks`, `speckit.analyze`, `speckit.implement`를 적용합니다. 기존 초안을 유지할지 다시 생성할지는 검토 중에 정하며 인수 기준은 후보로부터 분리합니다. 기존 README는 `git show 86d6471:README.md`로 열 수 있습니다. [초안 변경 기록](CHANGELOG.md), [Companion 매니페스트](.specify/extensions/companion/extension.yml)

코어 회귀에서 사용하는 계약과 독립 입력의 의미는 초기 명세 디렉터리에서 상세하게 정리합니다. 레코드와 합 타입, 문자열과 컬렉션, 정형 계약과 상태 전이의 모델 검사, 개발 도구와 Native AOT는 원래 초안의 후속 검토 범위에 남아 있습니다. [구현 계획](specs/001-air-core/plan.md), [기술 검토](specs/001-air-core/research.md), [데이터 모델](specs/001-air-core/data-model.md), [계약](specs/001-air-core/contracts/), [fixture](specs/001-air-core/fixtures/), [요구사항 검토표](specs/001-air-core/checklists/requirements.md)

여기까지 정리하면 AIRSharp는 승인 범위 안에서 구조화된 프로그램과 정책 변경을 검증하는 연구 프로토타입입니다. 고정 코호트에서의 바이트 재현과 수렴은 재생으로 확인할 수 있습니다. 언어별 생산성, 범용 최적성, 여러 운영 환경의 장기 비용은 별도의 비교가 필요한 범위입니다. [독립 블로그 회고](docs/airsharp-research-retrospective.ko.md)
