# 견적서 공통 화면 및 API 계약

화면은 외부 URL 없이 한 UTF-8 HTML 파일로 제출합니다. 브라우저에 표시할 텍스트는 한국어로 작성합니다. 저장값이나 사용자가 입력한 문자열은 HTML로 해석하지 않고 텍스트로 렌더링합니다.

## API

모든 호출은 같은 호스트 ./api 경로를 사용합니다. GET /api/sample은 QuoteInput 객체를 반환합니다. POST /api/calculate와 POST /api/quotes는 QuoteInput 전체를 받습니다. GET /api/quotes는 최신순 SavedQuote 배열을 반환합니다. GET /api/quotes/{id}는 SavedQuote 하나를 반환합니다. 잘못된 입력은 HTTP 400 및 {error:string}, 없는 견적은 HTTP 404로 응답합니다.

QuoteInput = {supplier:string,customer:string,number:string,issuedOn:"yyyy-MM-dd",validUntil:"yyyy-MM-dd",tier:0|1|2,coupon:bool,policy:1|2,items:[{description:string,unitPrice:int,quantity:int}],parentId:string|null}. tier 0은 일반, 1은 우수, 2는 VIP입니다. 신규와 복제의 parentId는 null입니다. 수정 시 열어 둔 SavedQuote의 id를 parentId로 보내고 견적번호를 유지합니다. 복제 시 새 견적번호를 부여합니다. 새 문서 정책은 초기 화면에서 1입니다.

POST /api/calculate는 QuoteAmounts를 반환합니다. QuoteAmounts = {lines:int[],subtotal:int,rate:int,discount:int,couponDiscount:int,net:int,shipping:int,vat:int,total:int,policy:int}. lines는 원래 품목 순서와 같습니다. 저장 응답 SavedQuote = {id:string,revision:int,savedAt:string,input:QuoteInput,amounts:QuoteAmounts}. 이전 발행본 열기에서는 응답의 amounts와 input.policy를 표시하고 새 정책으로 계산하지 않습니다. 이후 복제 또는 수정 버튼을 눌러 새 문서를 작성할 때에만 현재 화면의 신규 정책을 사용합니다.

## 실제 사용자 흐름과 테스트용 DOM

- 입력 ID는 supplier, customer, number, issuedOn, validUntil, tier, coupon입니다. tier 옵션 값은 0, 1, 2입니다.
- rows 컨테이너의 각 품목 행은 .qrow 클래스와 .item-name, .unit-price, .quantity 입력 및 .remove 버튼을 사용합니다. addLine으로 행을 추가합니다.
- sample은 서버의 예제를 로드합니다. calculate는 폼을 검증하고 서버 계산 결과를 갱신합니다. save는 신규 또는 수정 발행을 수행합니다. history는 발행본을 조회할 버튼을 포함하고 각 버튼에는 data-quote-id로 id를 기록합니다. 입력 및 금액은 조회한 발행본의 스냅숏을 표시합니다.
- clone은 현재 견적을 복제하며 번호 뒤에 -복제를 붙입니다. edit는 현재 저장된 견적에서 수정본 작성 상태로 전환합니다. newQuote는 입력을 새로 시작합니다. printQuote는 인쇄 대화 상자를 엽니다.
- 출력 ID는 subtotal, discount, couponDiscount, shipping, vat, total, policy입니다. 각 금액 요소의 data-value에는 표시 형식에 독립적인 정수 숫자를 저장합니다. policy에도 1 또는 2를 data-value로 저장합니다. success 또는 오류는 status 요소에 알립니다. 저장 완료 시 status.dataset.savedId에 저장 id를 설정합니다. 로드 완료 시 status.dataset.loadedId에 불러온 id를 설정합니다.
- 출력에는 공급자, 거래처, 견적번호, 발행일, 유효일, 품목명과 단가 및 수량, 할인, 배송, 부가세, 총액을 포함합니다. 인쇄 시 편집용 버튼과 목록을 숨깁니다. 일반 화면에는 입력 담당자가 필요한 상태와 금액만 표시합니다.
