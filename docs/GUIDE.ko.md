# Webflow Sentry 제작과 GitHub 배포 실습

목표는 **웹의 인증·접근 관련 응답과 네트워크 거부 기록이 한 시간대에 얼마나 자주 함께 나타나는지** 로컬에서 살펴보는 오픈소스 프로그램을 완성하는 것이다. 이 문서는 ZIP에 있는 전체 구현을 실행하고, 직접 다시 만들고, GitHub에 공개하는 순서로 구성했다. Python 기초와 터미널 사용 경험이 있으면 시작할 수 있다.

[실습 시작](#start) · [로그 준비](#input) · [구현](#build) · [검증](#test) · [공개](#publish) · [후속 프롬프트](PROMPTS.ko.md)

## A. 문제를 정의한다

운영자가 배포 직후 접근 거부가 늘었다는 문의를 받았다고 가정하자. 웹 로그에서 상태 코드 분포를 확인하고 네트워크 정책의 거부 기록을 같은 시간축에 표시한다. 어떤 시간대부터 운영 변경 이력을 확인할지 정하는 데 쓰인다. 초기 버전은 파일 두 개만 읽으며 소켓, 패킷 캡처, 클라우드 API, 실시간 차단을 사용하지 않는다.

|방법|장점|고려할 비용|
|---|---|---|
|로컬 파일 분석과 정적 보고서|예제를 그대로 재현하고 결과를 검토하기 쉽다|수집과 실행 사이에 지연이 있다|
|서버와 데이터베이스를 갖춘 대시보드|여러 사용자가 지난 기록을 검색하기 쉽다|인증, 데이터 보존, 서비스 운영이 필요하다|
|지속 실행하는 수집 에이전트|최신 데이터를 빠르게 반영할 수 있다|권한, 배포, 로그 회전과 누락 관리가 필요하다|

첫 버전은 로컬 방식이다. 웹과 네트워크를 각각 다른 단위로 다루고, 설명할 수 있는 집계 규칙부터 검증한다.

## B. 숫자의 의미부터 확정한다

- 401은 요청에 유효한 인증 자격이 없는 경우를 뜻한다. 403은 서버가 요청을 이해했지만 수행을 거부한 경우다. 5xx는 서버 오류 계열이다. [RFC 9110 §15](https://www.rfc-editor.org/rfc/rfc9110.html#section-15)
- 429는 일정 시간 동안 요청이 과도한 경우를 뜻한다. 합법적인 사용자의 재시도도 포함될 수 있다. [RFC 6585 §4](https://www.rfc-editor.org/rfc/rfc6585.html#section-4)
- VPC는 네트워크 인터페이스 관점의 흐름 레코드를 집계한다. REJECT에는 정책상 거부 외에 연결 종료 후 도착한 패킷도 들어갈 수 있다. SKIPDATA는 일부 기록이 누락됐다는 상태이고 NODATA는 해당 집계 구간에 트래픽이 없었다는 상태다. [AWS 필드 정의](https://docs.aws.amazon.com/vpc/latest/userguide/flow-log-records.html)
- 웹 1건, 흐름 1행, 패킷 1개, 사용자 1명은 서로 다른 단위다. 차단된 흐름이 웹 서버에 도달하지 않았을 수도 있다. 동시 발생만으로 동일 요청 또는 공격을 주장할 수 없다.

<a id="start"></a>
## C. 개발 환경을 준비한다

Linux, macOS, Windows WSL의 Bash를 기준으로 한다. [Python 3.12](https://www.python.org/downloads/)와 [Git](https://git-scm.com/downloads)을 준비한다. 원격 배포까지 하려면 [GitHub CLI](https://cli.github.com/)도 필요하다. 소스 파일을 열어 검토한 다음 실행한다. Python 런타임 의존성은 표준 라이브러리뿐이다.

```bash
python3 --version
git --version
gh --version
python3 -m zipfile -t wf-sentry.zip
python3 -m zipfile -e wf-sentry.zip .
cd wf-sentry
ls -a
python3 -B -m sentrykit --help
```

위 명령은 이 가이드와 함께 전달된 ZIP 기준이다. GitHub 소스 ZIP은 버전이 붙은 폴더를 생성할 수 있다. 이미 압축을 풀었다면 README.md와 sentrykit이 보이는 폴더로 바로 이동한다. 이후 명령은 별도 표시가 없으면 이 폴더에서 실행한다. gh가 없어도 Q절까지 실습할 수 있다.

## D. 첫 실행

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log > demo.html
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --format json > demo.json
```

브라우저의 파일 열기로 demo.html을 선택한다. 이 파일에는 CSS와 SVG가 포함된다. 웹 서버와 인터넷 연결 없이 열 수 있다. 표의 필터는 표만 바꾼다. 인쇄할 때는 전체 행이 나온다. 결과가 민감하면 인쇄 범위에 주의한다.

|기본 예제에서 확인할 항목|기대값|
|---|---|
|웹 전체 / 401·403·429 / 5xx|501 / 74 / 6|
|허용 / 거부 / 누락 상태|268 / 66 / 1|
|전체 구간 / 둘 중 하나 이상 기준 도달 / 동시 도달|24 / 5 / 3|
|동시 도달 시작 UTC|09:55, 10:00, 10:05|
|누락 상태가 있는 구간|09:35|

![실제 합성 보고서](demo.png)

## E. 저장소 지도를 만든다

|경로|역할|
|---|---|
|examples/generate.py|실제 로그 없이 동일한 예제를 생성|
|examples/nginx.conf.example|최소 필드만 기록하는 설정 조각|
|sentrykit/core.py|입력 제한, 형식 변환, 집계, 구간 분류|
|sentrykit/view.py 및 report.css|HTML, SVG, 표 필터와 인쇄 스타일|
|sentrykit/__main__.py|명령행 옵션, 파일 읽기, 출력 및 종료 코드|
|tests/test_app.py|함수 단위와 프로그램 전체 동작 검증|
|.agents/skills/webflow-review/SKILL.md|Codex로 합성 예제 재검증|
|.github/workflows/test.yml|push·PR마다 테스트|
|publish.py 및 MANIFEST.sha256|검증한 최초 배포본을 새 저장소에 공개|
|docs/RELEASE.md|첫 릴리스에 표시할 내용|

<a id="input"></a>
## F. Nginx 웹 입력을 만든다

먼저 예제 형식을 확인한다. 표준 combined 로그는 이 프로그램이 바로 읽을 수 없다.

```json
{"time":"2026-05-01T18:00:00+09:00","status":403}
```

소유하거나 관리하는 Nginx에서 적용할 때만 examples/nginx.conf.example을 참고한다. 기존 설정을 별도로 백업하고 먼저 개발 환경에서 확인한다. http 블록에 log_format을 넣고 기존 access_log 지시문이 있는 같은 범위에 추가로 기록한다. 자식 블록에 새로 지시문을 넣으면 상위 로그 설정의 상속이 달라질 수 있다. IP, URL, 쿼리, Cookie, Authorization을 이 출력에 추가하지 않는다.

```nginx
log_format sentry_min escape=json '{"time":"$time_iso8601","status":$status}';
access_log /var/log/nginx/sentry-min.jsonl sentry_min;
```

관리자 절차에 따라 nginx -t로 문법과 로그 경로를 확인하고 검증된 경우에만 기존 배포 절차로 반영한다. 기존 로그도 계속 기록되는지 확인한다. 필요하면 백업 설정으로 되돌리고 재검증한다. 회전된 파일의 완성된 구간만 가져온다. 이 프로젝트는 운영 설정을 변경하지 않는다. [Nginx 로그 모듈](https://nginx.org/en/docs/http/ngx_http_log_module.html) · [Nginx 변수](https://nginx.org/en/docs/http/ngx_http_core_module.html#variables)

## G. AWS 네트워크 입력을 준비한다

실습에는 AWS 계정이 필요 없다. 실제 업무에서는 이미 수집 권한이 있는 해당 서비스 범위의 내보내기 파일을 사용한다. ENI는 네트워크 인터페이스다. 여러 ENI를 무분별하게 섞으면 같은 통신이 여러 관측 지점에서 집계될 수 있다. AWS에서 새 수집을 구성할 경우 먼저 비용과 보존 정책을 검토한다.

1. VPC Flow Logs의 대상 ENI, 기록 대상 트래픽, 집계 간격을 확인한다. 허용과 거부를 모두 보려면 ALL 수집분을 선택한다.
2. 기본 v2 형식의 텍스트를 선택한다. CloudWatch 내보내기라면 각 이벤트의 메시지 본문만 필요하다. 자동으로 붙은 시각 열, JSON 포장, CSV, Parquet은 지원하지 않는다.
3. 열 순서는 아래와 같다. 첫 행에 아래 헤더가 있거나 아예 없어도 된다. 다른 열 순서나 확장 버전은 먼저 별도 변환이 필요하다.

```text
version account-id interface-id srcaddr dstaddr srcport dstport protocol packets bytes start end action log-status
2 000000000000 eni-00000000000000000 192.0.2.2 198.51.100.7 44000 443 6 3 150 1777626000 1777626059 REJECT OK
```

4. S3의 gzip 텍스트를 사용한다면 여유 공간과 파일 크기를 확인하고 접근이 제한된 로컬 폴더에서 단일 파일을 해제한다. 실제 운영 로그를 이 저장소에 복사하지 않는다.

```bash
umask 077
mkdir -p "$HOME/sentry-local"
# 다음은 본인이 내보낸 파일을 위 폴더에 둔 경우만 실행
gzip -dc "$HOME/sentry-local/flow.log.gz" > "$HOME/sentry-local/flow.txt"
```

원본은 입력 시스템에 그대로 남는다. 사용자 지정 형식과 지원되지 않는 결측값은 입력 거부 사유가 될 수 있다. [AWS 흐름 로그 레코드](https://docs.aws.amazon.com/vpc/latest/userguide/flow-log-records.html) · [S3로 내보내기](https://docs.aws.amazon.com/vpc/latest/userguide/flow-logs-s3.html)

## H. 수집 품질과 시간 범위를 점검한다

AWS start는 Unix 초이고 Nginx는 시간대가 포함된 문자열이다. 시계 동기화 상태, 관측 대상과 시작·종료 범위를 먼저 맞춘다. AWS 집계 간격이 10분이라면 5분 분석에 빈 구간이 나타날 수 있다. 가능하면 더 짧은 간격의 기존 기록을 사용한다. 이 도구는 시작 시각이 속한 한 칸에 흐름 한 행을 넣는다. 기간 전체에 나누지 않는다. 겹치는 파일을 두 번 넣으면 중복을 제거하지 못한다. 행이 없다는 사실만으로 실제 트래픽이 0이라고 결론 내리지 않는다.

<a id="build"></a>
## I. 실습용 복사본을 만든다

원본의 배포 체크섬을 유지하려면 별도 실습 폴더에서 작업한다. 동봉한 합성 예제만 있는 초기 상태에서 실행한다.

```bash
mkdir ../sentry-lab
cp -R sentrykit tests examples ../sentry-lab/
cd ../sentry-lab
python3 -B -m unittest discover -s tests -v
```

빈 파일부터 구현하려면 실습 폴더에서만 core.py를 core_reference.py로 이름을 바꾸고 core.py를 새로 만든다. 기존 파일을 열어 J~M 순서대로 해당 함수의 역할을 설명하고 작성한다. 코드가 막히면 원본과 한 함수씩 비교한다. 테스트 모듈을 모두 불러오려면 analyze까지 작성해야 한다.

## J. 입력 읽기와 검증을 분리한다

rows는 바이너리 파일에서 한 행씩 최대 4,097바이트를 읽는다. 4,096바이트보다 길면 거부한다. 줄바꿈과 헤더도 제한에 포함한다. 파일당 10만 행 및 32 MiB 제한을 추가한다. JSON 파서 앞에 한도를 둬야 초대형 입력을 파싱하는 비용을 줄일 수 있다. [Python json 문서](https://docs.python.org/3/library/json.html)

web_event는 json.loads의 object_pairs_hook으로 중복 키를 검사한다. time과 status 두 키를 정확히 요구한다. 시간대가 없는 문자열, 잘못된 날짜, 100~599 밖의 코드, 정수처럼 동작하는 bool을 거부한다. auth라는 내부 필드는 401·403·429 합계다. 로그인 실패 수로 해석하지 않는다.

flow_event는 버전과 열 개수, 시작과 종료의 순서, action과 log-status의 조합을 먼저 본다. OK일 때 주소와 숫자 필드를 검사한다. SKIPDATA 및 NODATA는 품질 지표로만 기록한다. 모든 AWS 변형을 검증하지 않으며 계정 ID와 ENI의 실재 여부도 검증하지 않는다.

## K. 5분 구간으로 변환한다

```python
bucket = unix_seconds // 300
start_seconds = bucket * 300
```

09:04:59와 09:05:00은 다른 구간이다. UTC로 맞춰 정렬한 뒤 가장 이른 구간부터 마지막 구간까지 빈 칸을 채운다. 최대 288칸은 UTC 경계에 맞춘 24시간 분량이다. 달력상 두 날짜에 걸쳐도 288칸까지 처리한다. 날짜 범위는 UTC 기준 1970년부터 2099년까지다.

## L. 신호를 계산한다

```python
web_hit = counts["auth"] >= web_min
net_hit = counts["reject"] >= flow_min
```

두 조건 모두 참이면 both, 하나면 web 또는 vpc, 둘 다 아니면 none이다. 5xx는 장애를 살펴볼 때 참고하도록 따로 세며 판정에는 넣지 않았다. 기본 5와 5는 합성 실습을 위한 값이다. 표준에서 정한 위험 수치가 아니다.

## M. 결과를 안전하게 표시한다

결과 객체에는 정규화한 시각, 고정된 분류명, 정수만 넣는다. 원본 문자열이나 로그의 URL을 HTML에 삽입하지 않는다. HTML은 로컬 CSS, SVG, 라디오 버튼으로 구성되고 외부 스크립트를 부르지 않는다. 파일 내용의 오류는 부분 집계를 출력하지 않고 코드 2로 종료한다. 인자 오류는 argparse가 별도로 처리한다. 셸의 > 기호는 실행 전에 대상 파일을 비울 수 있으므로 이전 결과를 보존하려면 새 파일명을 사용한다.

<a id="test"></a>
## N. 자동 검증을 실행한다

```bash
python3 -B -m unittest discover -s tests -v
cd -
```

실습 폴더를 만들지 않았다면 마지막 이동 명령은 생략한다. tests/test_app.py의 15개 테스트는 정상 집계, 기준 변경, 시간대, 구간 경계, 누락, 날짜 한도, 헤더, 품질 상태, IPv6, 원문 비출력, 잘못된 웹·흐름 입력, 크기 제한, CLI 성공과 실패를 확인한다.

## O. 임계값을 바꿔 본다

```bash
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --web-min 10 --flow-min 10 > strict.html
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --web-min 0
echo "$?"
```

첫 보고서의 동시 도달은 10:00 UTC 한 구간으로 줄어든다. 두 번째 명령은 2를 반환해야 한다. 실제 임계값은 유사한 요일과 시간대의 평소 분포에서 시작해, 정상 배포·점검 시간에 불필요한 알림이 얼마나 생기는지 기록하며 조정한다.

## P. 운영 데이터는 로컬에서만 처리한다

앞서 준비한 입력 두 개에 대한 읽기 권한이 있을 때 사용한다. 결과에는 정확한 시각과 활동량이 있으므로 공유 전 검토한다. 집계는 익명성을 보장하지 않는다. [OWASP 로그 데이터 제외 지침](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html#data-to-exclude)

```bash
umask 077
base="$HOME/sentry-local"
out=$(mktemp "$base/report.XXXXXX") && python3 -B -m sentrykit \
  --web "$base/web.jsonl" --flow "$base/flow.txt" > "$out" && mv -n "$out" "$out.html"
```

시간대와 업무 변경 기록을 먼저 비교한다. SKIPDATA가 있으면 수집 상태를 확인한다. 정상적인 권한 정책 변경, 요청량 변화, 클라이언트 재시도도 가능한 설명이다. 결과만 보고 방화벽 정책을 변경하지 않는다.

## Q. Codex 스킬로 같은 검사를 반복한다

저장소 루트를 Codex에서 열고 대화창에 다음 문장을 입력한다. 셸에 입력하지 않는다.

```text
$webflow-review 합성 예제에서 기본 기준과 10/10을 비교해 주고 결과의 한계를 설명해 줘.
```

SKILL.md의 name과 description은 선택 조건을 정한다. 본문은 허용된 명령과 성공 기준을 담는다. 정상 호출에서는 3구간과 1구간이 나오는지, 실제 운영 로그를 요청했을 때 읽지 않는지, README 번역 요청에서 불필요하게 호출되지 않는지 각각 평가한다. [Codex 스킬 문서](https://developers.openai.com/codex/skills/)

<a id="publish"></a>
## R. 공개할 내용을 점검한다

GitHub 배포 범위는 **개인 계정의 새 공개 저장소 wf-sentry, main 브랜치, v0.1.0 릴리스**다. 실행 중인 웹 서비스를 외부에 노출하거나 운영 보고서를 게시하지 않는다. GitHub Releases가 자동 제공하는 소스 ZIP에 실행 코드와 문서가 포함된다.

1. 배포 전 LICENSE의 MIT 조건과 권리자 표기를 확인한다. [MIT 조건](https://choosealicense.com/licenses/mit/)
2. README, SECURITY, CONTRIBUTING, 예제, 스크린샷을 확인한다. 실제 로그를 examples 아래에 넣지 않는다.
3. MANIFEST.sha256은 이 배포본에서 복사할 파일의 목록과 SHA-256이다. 자체 서명이 없으므로 신뢰할 수 있는 원본으로부터 받았는지 별도로 확인한다. 원본 배포본을 고쳤다면 자동 공개 대신 변경 사항을 검토하고 W절의 작업 흐름을 사용한다.
4. 아래 명령을 실행한다. Git 2.28 이상이 필요하다. 네트워크 호출과 원격 변경은 없다.

```bash
python3 -B publish.py
```

Dry run OK와 공개할 파일 목록을 확인한다. 배포 도구는 목록에 있는 파일만 임시 폴더에 복사한 뒤 테스트하고 Git 스테이징까지 확인한다. 현재 폴더의 Git 이력이나 별도 로그는 복사하지 않는다.

## S. GitHub 인증을 확인한다

사용자가 관리하는 로컬 PC에서 실행한다. 비밀번호와 토큰을 채팅, 소스 코드, 명령 인자에 입력하지 않는다.

```bash
gh auth status --hostname github.com
gh api user --jq .login
```

인증이 없으면 다음을 실행하고 GitHub에서 직접 로그인한다. 워크플로 파일을 게시할 권한이 필요하다. 이미 인증한 계정의 OAuth 권한만 부족한 경우에는 gh auth refresh -h github.com -s workflow를 검토한다. [GitHub CLI 로그인](https://cli.github.com/manual/gh_auth_login)

```bash
gh auth login --hostname github.com --git-protocol https --web --scopes workflow
gh api user --jq .login
```

401이 계속되면 해당 환경에서 계정 연결을 갱신한다. 관리형 환경이 제공하는 인증 값이 개인 PC의 로그인과 다를 수 있다. 인증 관련 환경변수의 값을 출력하거나 공유하지 않는다.

## T. 새 개인 저장소를 자동으로 공개한다

**이 단계는 공개 게시 작업이다.** 기존에 같은 이름의 저장소가 있으면 이 절을 건너뛰고 V절을 참고한다. 아래 YOUR_LOGIN을 S절에서 확인한 정확한 사용자명으로 바꾼다. 원본 ZIP을 풀고 R절 검사를 통과한 폴더에서 실행한다.

```bash
python3 -B publish.py --publish YOUR_LOGIN
```

스크립트의 순서와 중단 지점은 다음과 같다.

1. 체크섬과 15개 테스트를 확인하고 임시 Git 저장소를 준비한다.
2. 로그인 이름 일치 여부를 확인한다. GitHub의 ID 기반 noreply 주소로 최초 커밋을 만든다.
3. gh repo create로 새 공개 저장소를 만든다. 실패 시 기존 저장소에는 push하지 않는다. [gh repo create](https://cli.github.com/manual/gh_repo_create)
4. HTTPS로 main에 한 번 push하고 원격 커밋의 Git 트리와 로컬 트리를 비교한다.
5. 해당 커밋의 push 이벤트로 생성된 Tests 워크플로를 최대 약 3분간 찾고, 발견하면 완료 상태를 기다린다. 성공이 아니면 릴리스를 만들지 않는다. [gh run list](https://cli.github.com/manual/gh_run_list) · [gh run watch](https://cli.github.com/manual/gh_run_watch)
6. 성공한 커밋을 대상으로 v0.1.0 태그와 릴리스를 만든 뒤 릴리스 URL을 조회한다. 릴리스 노트는 docs/RELEASE.md다. [gh release create](https://cli.github.com/manual/gh_release_create)

초기 공개용 임시 Git 저장소는 명령 종료 시 정리된다. 성공 후에는 아래처럼 새 폴더로 clone해 계속 개발한다.

```bash
gh repo clone YOUR_LOGIN/wf-sentry ../wf-sentry-dev
cd ../wf-sentry-dev
python3 -B -m unittest discover -s tests -v
```

## U. 실제 게시 결과를 확인한다

```bash
gh repo view YOUR_LOGIN/wf-sentry --json url,visibility,defaultBranchRef
gh run list -R YOUR_LOGIN/wf-sentry --limit 3
gh release view v0.1.0 -R YOUR_LOGIN/wf-sentry --json url,tagName,isDraft
```

공개 범위 PUBLIC, 기본 브랜치 main, 해당 커밋의 Tests 성공, isDraft가 false인지 본다. GitHub에서 README 이미지와 문서 링크도 확인한다. 테스트용 로컬 커밋이나 로컬 태그는 원격 게시 증거가 될 수 없다.

## V. 실패 위치별 복구

|현상|조치|
|---|---|
|No module named sentrykit|현재 폴더에 README.md와 sentrykit이 있는지 확인한다.|
|Input rejected|예제부터 다시 실행한다. ISO 시간대, 14열, 한도, BOM, 빈 줄, 범위를 순서대로 확인한다.|
|Changed release file|파일이 바뀌었다. 원본 ZIP을 새 폴더에 풀어 사용하고 바꾼 파일은 별도로 검토한다.|
|저장소 이름 충돌|동일한 이름의 기존 프로젝트를 덮어쓰지 않는다. 본인이 준비한 저장소면 아래 절차를 따른다.|
|저장소만 생성되고 push 실패|권한과 브랜치 규칙을 확인한다. 아래 절차로 복구한다.|
|워크플로 없음 또는 보류|Actions 허용 여부, 워크플로 파일, 승인 요청, push 커밋을 확인한다. 코드가 같고 CI가 통과했다면 다음 명령을 실행한다.|
|릴리스가 이미 존재|gh release view로 확인한다. 기존 태그를 지우거나 강제 이동하지 않는다.|

```bash
python3 -B publish.py --release-only YOUR_LOGIN
```

위 명령은 main의 트리가 동봉한 파일과 정확히 같고 해당 push의 Tests가 통과했을 때만 게시한다. 이미 README가 있는 본인 전용 저장소로 복구할 때는 다음을 **원본 배포 폴더**에서 시작한다. 기존 README 등 같은 경로가 바뀌므로 먼저 본인이 새로 준비한 빈 프로젝트인지 확인한다. 하위 폴더에 기존 프로젝트가 있으면 멈춘다.

```bash
python3 -B publish.py
gh repo clone YOUR_LOGIN/wf-sentry ../webflow-recovery
git -C ../webflow-recovery status --short
git -C ../webflow-recovery ls-files
```

비어 있거나 초기 README만 있는 경우에 아래를 실행한다. 다른 파일과 기존 작업이 있다면 복사하지 않는다. 기본 브랜치가 main인지 확인한다. 커밋 전에 Git의 사용자명과 이메일 공개 범위를 확인한다.

```bash
python3 - <<'PY'
from pathlib import Path
from publish import copy_verified
copy_verified(Path("../webflow-recovery"))
PY
cd ../webflow-recovery
git add -- .agents .github .gitattributes .gitignore CONTRIBUTING.md LICENSE README.md SECURITY.md MANIFEST.sha256 docs examples publish.py sentrykit tests
git diff --cached --stat
git diff --cached --check
python3 -B -m unittest discover -s tests -v
git commit -m "Publish Webflow Sentry v0.1.0"
git push origin HEAD:main
python3 -B publish.py --release-only YOUR_LOGIN
```

## W. 첫 기여를 만든다

공개한 저장소를 clone한 개발 폴더에서 새 브랜치를 만든다.

```bash
git switch -c test/threshold-equality
```

tests/test_app.py의 TestReport 클래스 안에 다음 메서드를 넣는다. 웹과 네트워크가 기준에 정확히 도달할 때도 both가 되는지를 검증한다.

```python
    def test_equality(self):
        flow = F.replace(b"ACCEPT", b"REJECT")
        result = run(W, flow, web_min=1, flow_min=1)
        self.assertEqual(result["windows"][0]["flag"], "both")
```

```bash
python3 -B -m unittest discover -s tests -v
git diff -- tests/test_app.py
git add tests/test_app.py
git commit -m "Cover exact threshold equality"
git push -u origin test/threshold-equality
gh pr create --title "Test threshold equality" --body "Cover one HTTP event and one REJECT at the exact thresholds."
```

16개 테스트 통과와 PR의 CI 상태를 확인한다. MANIFEST.sha256은 최초 배포 파일용 스냅샷이다. 이후 버전에서는 별도 검토를 거쳐 공개 목록과 해시, 릴리스 노트, 버전 상수를 함께 갱신해야 한다. 새 버전부터는 기존 저장소에서 PR을 병합하고 Actions가 성공한 커밋을 지정해 gh release create를 사용한다. 초기 저장소 생성 명령은 반복하지 않는다.

## X. 유지관리 기본 설정

- Settings → Advanced Security에서 Private vulnerability reporting을 활성화한다. 사용할 수 없다면 SECURITY.md에 실제 비공개 연락 경로를 기재한다. [GitHub 비공개 제보 설정](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository)
- Actions는 contents 읽기만 허용하고 checkout의 자격 증명 유지를 껐다. 의존성은 전체 커밋 SHA로 고정했다. 정기적으로 [공식 릴리스](https://github.com/actions/checkout/releases)와 비교해 갱신한다. [GitHub Actions 보안 지침](https://docs.github.com/en/actions/reference/security/secure-use)
- PR의 합성 데이터 여부를 확인한다. GitHub Actions 로그나 이슈 본문에 운영 자료를 복사하지 않는다. 필요하면 main 보호 규칙에 Tests 성공을 추가한다.

## Y. 다음 버전을 결정한다

|버전 후보|사용자 문제|완료 기준|
|---|---|---|
|0.1.1|경계에서 분류가 틀릴까 걱정된다|동일 기준 테스트 및 문서 보완|
|0.2.0|AWS 집계 간격이 10분이다|5분과 10분 구간 선택, 날짜 경계와 한도 테스트|
|0.3.0|주간 변화가 궁금하다|여러 개의 집계 JSON을 비교하고 출처 누락을 별도 표시|

신규 기능은 합성 데이터에서 검증한 뒤 추가한다. 필요한 입력과 공개되는 정보가 늘어나면 데이터 흐름을 먼저 검토한다.

## Z. 완료 기록과 포트폴리오

README와 릴리스 주소, 커밋 SHA, CI 실행 링크, 로컬 OS와 Python 버전, 합성 보고서, 기준 변경 결과, 남은 한계를 기록한다. 예를 들면 “웹 501건과 VPC 335행을 UTC 24개 구간에 정렬했다. 두 기준을 5에서 10으로 조정하자 동시 도달 구간이 3개에서 1개로 줄었다. 누락 상태 1행은 별도 표기했다.”라고 설명할 수 있다. 이 숫자는 합성 실험 결과다. 실제 탐지 정확도와 구별한다.

다음 실습은 [단계별 프롬프트](PROMPTS.ko.md)를 사용한다.
