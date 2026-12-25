# 외부 참조 대조 명령과 승인 입력

`air conformance-external`에는 AIR 0.2 후보, 기존 함수 계약과 기대 해시, 별도의 외부 승인 매니페스트와 기대 해시, 자산 루트, 독립 사례와 기대 해시, 새 출력 디렉터리를 전달합니다. [실행 예제](../../../docs/EXTERNAL003-ACCEPTANCE.md)

| 옵션 | 값 |
| --- | --- |
| `--contract`, `--approved-sha256` | 함수 서명, 빈 효과와 허용 실패를 담은 AIR 0.1 계약의 파일 및 소문자 SHA-256 |
| `--external-contract`, `--approved-external-sha256` | 아래 승인 매니페스트 파일 및 소문자 SHA-256 |
| `--assets` | DLL이 있는 디렉터리 또는 NuGet 피드 및 잠금 파일의 상위 디렉터리 |
| `--cases`, `--approved-cases-sha256` | 독립 기대값 JSON 파일 및 소문자 SHA-256 |
| `--out` | 인수를 통과한 결과를 저장할 새 디렉터리 |

## 승인 매니페스트

최상위에는 `schemaVersion: "0.2"`, `tfm: "net10.0"`, `rid: "linux-x64"`, `source: "dll" | "nuget"`, `assets` 및 `apis`를 둡니다.

- `assets` 항목은 `name`, `version`, `culture`, `publicKeyToken`, `sha256`을 갖습니다. 중립 문화권과 서명되지 않은 공개 키 토큰은 빈 문자열을 씁니다. DLL은 `<name>.dll`을 읽습니다. NuGet 항목에는 `package`를 추가하고 `lib/net10.0/<name>.dll`을 선택합니다.
- `apis` 항목은 `reference`, `api`, `assembly`, `type`, `member`, `parameters`, `returns`, `effects`, `failures`를 갖습니다. 효과는 빈 배열입니다. 실패는 빈 배열 또는 `["overflow"]`입니다. [예시 API 목록](../fixtures/fee.apis.json)
- NuGet에는 `lock`을 추가합니다. `file`에는 `packages.lock.json`, `sha256`에는 그 파일의 해시, `root`와 `version`에는 루트 ID와 정확한 버전, `feed`에는 로컬 피드 디렉터리 이름을 씁니다. 승인자가 별도 작업 공간에서 같은 고정 로컬 피드를 사용해 `dotnet restore --locked-mode`를 확인합니다.
- CLI는 승인한 NuGet 잠금의 패키지별 콘텐츠 해시와 자산 SHA-256, 실제 PE 식별자를 확인합니다. 패키지 코드 또는 MSBuild 타깃을 실행하지 않습니다. 입력 오류는 상태 2, 정책 위반은 상태 3, 정적 도구 또는 산출물 문제는 상태 4, 격리 또는 대조 실패는 상태 5를 사용합니다.
