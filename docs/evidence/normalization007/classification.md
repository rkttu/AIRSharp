# 기능 007 기준선의 17가지 복합 주문 코드

기능 005의 PE에서 `OrderTotal` 메서드 바이트를 읽었고 기능 006의 WASM 코드 섹션을 디코딩했습니다. 네 지표의 모든 동일 시행쌍이 일치합니다. 각 지표에서 780쌍 중 69쌍이 같고 711쌍이 다릅니다. 서로 다른 그룹 사이에서 DLL 메타데이터만 달라진 사례는 없었습니다. 실험 스크립트가 원래 수치와 실제 파일 해시를 대조합니다. [기능 005 원본 및 결과](../prompt-binary005/) [기능 006 결과](../wasm006/summary.json)

## 회원 할인, 쿠폰, 배송에 따른 분류

표의 세 열은 각 그룹의 독립된 AIR 구조 차이를 기록합니다. 모든 그룹은 양수 주문 분기에서 등급 할인과 쿠폰액을 순서대로 뺍니다.

- **T1** 상위 금액 구간을 먼저 판단하고 하위 구간에서는 회원 여부를 먼저 검사합니다.
- **T2** 상위 금액 구간을 먼저 판단하고 하위 구간에서는 60,000원 경계를 먼저 검사합니다.
- **T3** 하위 구간에서 회원 여부와 60,000원 비교를 bool 조건식으로 만들고 할인액을 선택합니다.
- **T4** 회원 여부를 먼저 검사한 후 각 회원 분기에서 금액 구간을 판단합니다.
- **Q1** 쿠폰 유무를 먼저 보고 회원 여부에 따라 기준 금액을 선택한 뒤 원금과 한 번 비교합니다.
- **Q2** 쿠폰 유무와 75,000원 경계를 먼저 보고 회원에게 100,000원 조건을 추가합니다.
- **Q3** Q1의 쿠폰 유무 및 금액 조건을 bool로 만든 뒤 3,000원 또는 0원을 선택합니다.
- **Q4** Q2의 75,000원 및 회원 조건을 bool로 만든 뒤 최외곽에서 3,000원 또는 0원을 선택합니다.
- **Q5** 쿠폰 분기에서 회원 여부로 나눈 다음 각 분기에서 별도로 금액을 비교합니다.
- **Q6** 쿠폰 유무와 75,000원 경계를 먼저 보고 100,000원 회원 조건을 bool 조건의 결과로 분리합니다.
- **S1** 순액에 `순액 < 55000 ? 2500 : 0`을 더합니다.
- **S2** 순액에 `55000 <= 순액 ? 0 : 2500`을 더합니다.
- **S3** `순액 < 55000`을 검사하고 순액에 2,500원을 더한 값 또는 순액을 반환합니다.
- **S4** `55000 <= 순액`을 검사하고 순액 또는 순액에 2,500원을 더한 값을 반환합니다.
- **S5** 원금이 55,000원 미만이거나 회원이며 원금이 60,000원 이상 61,000원 미만인 경우에 2,500원을 더합니다.

| 그룹 및 대표 AIR | 시행 ID | 등급 | 쿠폰 | 배송 | 실제 명령 |
| --- | --- | --- | --- | --- | --- |
| B01 [P01](../prompt-binary005/trials/P01/response.air.json) | P01 P03 P05 P06 P07 P12 P19 R04 R06 R20 | T1 | Q1 | S1 | [IL](representatives/B01-P01.il) [WASM](representatives/B01-P01.wasm.txt) |
| B02 [P02](../prompt-binary005/trials/P02/response.air.json) | P02 | T2 | Q2 | S1 | [IL](representatives/B02-P02.il) [WASM](representatives/B02-P02.wasm.txt) |
| B03 [P04](../prompt-binary005/trials/P04/response.air.json) | P04 P13 R05 | T3 | Q3 | S1 | [IL](representatives/B03-P04.il) [WASM](representatives/B03-P04.wasm.txt) |
| B04 [P08](../prompt-binary005/trials/P08/response.air.json) | P08 R09 R19 | T1 | Q2 | S1 | [IL](representatives/B04-P08.il) [WASM](representatives/B04-P08.wasm.txt) |
| B05 [P09](../prompt-binary005/trials/P09/response.air.json) | P09 | T1 | Q4 | S3 | [IL](representatives/B05-P09.il) [WASM](representatives/B05-P09.wasm.txt) |
| B06 [P10](../prompt-binary005/trials/P10/response.air.json) | P10 R15 R16 | T1 | Q2 | S2 | [IL](representatives/B06-P10.il) [WASM](representatives/B06-P10.wasm.txt) |
| B07 [P11](../prompt-binary005/trials/P11/response.air.json) | P11 P14 P16 | T1 | Q1 | S3 | [IL](representatives/B07-P11.il) [WASM](representatives/B07-P11.wasm.txt) |
| B08 [P15](../prompt-binary005/trials/P15/response.air.json) | P15 | T2 | Q3 | S2 | [IL](representatives/B08-P15.il) [WASM](representatives/B08-P15.wasm.txt) |
| B09 [P17](../prompt-binary005/trials/P17/response.air.json) | P17 R03 | T3 | Q3 | S2 | [IL](representatives/B09-P17.il) [WASM](representatives/B09-P17.wasm.txt) |
| B10 [P18](../prompt-binary005/trials/P18/response.air.json) | P18 P20 | T1 | Q1 | S4 | [IL](representatives/B10-P18.il) [WASM](representatives/B10-P18.wasm.txt) |
| B11 [R01](../prompt-binary005/trials/R01/response.air.json) | R01 | T1 | Q3 | S1 | [IL](representatives/B11-R01.il) [WASM](representatives/B11-R01.wasm.txt) |
| B12 [R02](../prompt-binary005/trials/R02/response.air.json) | R02 R08 R13 R14 R17 | T1 | Q1 | S2 | [IL](representatives/B12-R02.il) [WASM](representatives/B12-R02.wasm.txt) |
| B13 [R07](../prompt-binary005/trials/R07/response.air.json) | R07 | T4 | Q5 | S1 | [IL](representatives/B13-R07.il) [WASM](representatives/B13-R07.wasm.txt) |
| B14 [R10](../prompt-binary005/trials/R10/response.air.json) | R10 | T1 | Q5 | S1 | [IL](representatives/B14-R10.il) [WASM](representatives/B14-R10.wasm.txt) |
| B15 [R11](../prompt-binary005/trials/R11/response.air.json) | R11 | T3 | Q3 | S3 | [IL](representatives/B15-R11.il) [WASM](representatives/B15-R11.wasm.txt) |
| B16 [R12](../prompt-binary005/trials/R12/response.air.json) | R12 | T1 | Q3 | S2 | [IL](representatives/B16-R12.il) [WASM](representatives/B16-R12.wasm.txt) |
| B17 [R18](../prompt-binary005/trials/R18/response.air.json) | R18 | T1 | Q6 | S5 | [IL](representatives/B17-R18.il) [WASM](representatives/B17-R18.wasm.txt) |

## 실제 명령이 갈린 이유

P01은 Q1에서 회원 플래그로 100,000 또는 75,000을 선택하고 원금을 읽습니다. P02는 Q2에서 75,000 경계를 먼저 판정합니다. 그 결과 CIL에 남는 분기 타깃과 명령 배치가 달라집니다. WASM도 동일한 AIR 평가 구조를 반영합니다. P09와 P18은 S3 및 S4의 반대 부등호 방향과 전체 순액을 계산하는 분기 암을 각각 방출합니다. P01의 S1에서는 분기의 두 결과가 배송비 상수이고 순액과 더하는 연산은 분기 밖에 있습니다. R18은 S5에서 55,000, 60,000, 61,000원 경계를 원금에 적용합니다. 배송 조건에 순액 산술을 다시 방출하지 않습니다. [P01 및 P02의 명령 비교](representatives/) [단계별 그룹 이동 및 780쌍 대조](results.json)
