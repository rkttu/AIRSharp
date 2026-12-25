# Windows 견적서 앱 실행

Windows x64에서 해당 방식의 폴더 전체를 유지하고 `QuoteDesk.exe`를 두 번 클릭합니다. .NET 10 ASP.NET Core Runtime을 사용합니다. 기본 브라우저에 견적서 화면이 열립니다. 화면의 **예제 불러오기**와 **계산**으로 내장 견적을 확인할 수 있습니다. **발행 저장**으로 저장하고 **인쇄 / PDF**로 브라우저 인쇄 화면을 엽니다. 화면의 **앱 종료**로 저장 호스트를 닫습니다.

| 방식 | VIP 15% 실행 파일 | 샘플 PDF |
| --- | --- | --- |
| 대화형 | [QuoteDesk.exe](../../artifacts/quote-app-009/apps/conversation/edit-final/QuoteDesk.exe) | [145,200원 발행본](../../artifacts/quote-app-009/conversation/policy-qa/original-quote.pdf), [136,950원 수정본](../../artifacts/quote-app-009/conversation/policy-qa/revision-quote.pdf) |
| Spec Kit | [QuoteDesk.exe](../../artifacts/quote-app-009/apps/speckit/edit-final/QuoteDesk.exe) | [145,200원 발행본](../../artifacts/quote-app-009/speckit/policy-qa/original-quote.pdf), [136,950원 수정본](../../artifacts/quote-app-009/speckit/policy-qa/revision-quote.pdf) |

방식마다 `%LOCALAPPDATA%\AIRSharp\Quotes` 아래에 별도 저장 폴더를 사용합니다. 같은 방식의 VIP 10% 버전과 15% 버전은 같은 폴더를 사용합니다. 발행 목록에서 이전 가격의 견적을 열 수 있습니다. [동작 및 재현 보고서](../../docs/evidence/quote-app009/report.md)
