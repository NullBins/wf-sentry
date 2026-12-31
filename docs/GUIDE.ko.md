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
python3 -m zipfile -t wf-sentry-0.2.0.zip
python3 -m zipfile -e wf-sentry-0.2.0.zip .
cd wf-sentry-0.2.0
ls -a
python3 -B -m sentrykit --help
```

위 명령은 [v0.2.0의 Source code (zip)](https://github.com/NullBins/wf-sentry/releases/tag/v0.2.0) 기준이다. GitHub 소스 ZIP은 버전이 붙은 폴더를 생성할 수 있다. 이미 압축을 풀었다면 README.md와 sentrykit이 보이는 폴더로 바로 이동한다. 이후 명령은 별도 표시가 없으면 이 폴더에서 실행한다. Q절까지는 GitHub CLI가 필요 없다.

## D. 첫 실행

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log > demo.html
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --format json > demo.json
```

브라우저의 파일 열기로 demo.html을 선택한다. 아래 표는 기본 5분 보기 기준이다. 이 파일에는 CSS와 SVG가 포함된다. 웹 서버와 인터넷 연결 없이 열 수 있다. 표의 필터는 표만 바꾼다. 인쇄할 때는 전체 행이 나온다. 결과가 민감하면 인쇄 범위에 주의한다.

|기본 예제에서 확인할 항목|기대값|
|---|---|
|웹 전체 / 401·403·429 / 5xx|501 / 74 / 6|
|허용 / 거부 / 누락 상태|268 / 66 / 1|
|전체 구간 / 둘 중 하나 이상 기준 도달 / 동시 도달|24 / 5 / 3|
|동시 도달 시작 UTC|09:55, 10:00, 10:05|
|누락 상태가 있는 구간|09:35|

상단에서 10분을 선택한다. 전체는 12구간, 어느 한 기준 이상 도달은 7구간, 동시 도달은 09:50, 10:00, 10:30 UTC의 3구간이다. 누락 표시는 09:30 구간에 있다. 아래 화면은 10분 보기다.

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
|README.md 및 README.en.md|한국어 및 영어 사용법|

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

## K. UTC 기준 5분과 10분 구간을 만든다

```python
base = unix_seconds // 300
bucket = base // (minutes // 5)
start_seconds = bucket * minutes * 60
```

입력을 한 번 읽어 5분 단위로 세고 10분 보기에서는 UTC 경계에 맞춰 두 칸의 건수를 합친다. 09:09:59는 09:00 구간에, 09:10:00은 09:10 구간에 속한다. 첫 관측이 09:07이라도 10분 구간은 09:00에 시작한다. 가장 이른 구간부터 마지막 구간까지 빈 칸도 채운다.

자정을 지나도 되지만 정렬된 구간의 합은 최대 24시간이다. 5분은 288칸, 10분은 144칸까지다. 예를 들어 09:05부터 다음 날 09:00까지 기록이 있으면 5분 288칸이지만 10분은 145칸이다. 이때 5분으로 실행하면 HTML에 5분 보기만 표시하고 10분을 요청하면 코드 2로 거부한다. 날짜 범위는 UTC 기준 1970년부터 2099년까지다.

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

실습 폴더를 만들지 않았다면 마지막 이동 명령은 생략한다. tests/test_app.py의 25개 테스트는 정상 집계, 기준 변경, 시간대, 구간 경계, 누락, 날짜 한도, 헤더, 품질 상태, IPv6, 원문 비출력, 잘못된 웹·흐름 입력, 크기 제한, CLI 성공과 실패를 확인한다.

## O. 구간 길이와 임계값을 각각 비교한다

```bash
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --minutes 10 > ten.html
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --minutes 10 --format json > ten.json
```

HTML은 처음 열리는 구간을 지정한다. 최신 브라우저에서 상단의 분석 구간을 전환해 본다. HTML에는 두 보기의 집계가 포함될 수 있으니 10분 단위로만 전달해야 할 경우 JSON을 사용한다. JSON은 선택한 구간만 기록하며 schema는 1, minutes는 5 또는 10이다. 예제에서 10:30과 10:35의 웹 합계는 각각 2와 3이다. 10분으로 합치면 웹 5건, 거부 8건으로 두 조건을 충족한다. 기준은 구간당 절대 건수이며 자동으로 두 배가 되지 않는다.

다음은 기본 5분 보기에서 기준값만 변경하는 실습이다.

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
## R. 배포할 파일을 확인한다

개발은 Git으로 복제한 저장소에서 진행한다. 아래 단계는 기존 저장소의 유지관리자를 위한 절차다. 첫 배포용 스크립트는 v0.1.0 태그에만 남아 있다.

```bash
git status --short
git diff --check
git ls-files
```

## S. 입력과 출력의 공개 범위를 점검한다

예제 두 파일과 화면 캡처가 합성 데이터인지 확인한다. 실제 보고서와 원본, 자격 정보는 저장소에 넣지 않는다. 보고서를 공유할 때는 선택하지 않은 구간의 집계도 HTML에 들어갈 수 있다는 점을 확인한다.

## T. 변경을 검증한다

테스트를 실행하고 5분과 10분 JSON의 totals가 일치하는지 확인한다. 날짜 경계와 빈 구간도 검증한다. README 두 언어의 명령과 예제 결과를 함께 갱신한다.

## U. 변경을 제출한다

개발 브랜치에서 수정한 파일만 스테이징한 뒤 git diff --cached로 검토한다. PR에는 변경 이유와 재현 명령, 결과를 기록한다. [기여 방법](../CONTRIBUTING.md)을 참고한다.

## V. CI 결과를 확인한다

GitHub Actions는 공개 저장소에서 이벤트의 정확한 커밋을 가져온다. SHA-1과 SHA-256을 구분하고 HEAD가 실행 대상과 일치할 때만 테스트한다. 비공개 저장소에서는 별도 인증 설정이 필요하다. [GitHub Actions 보안 지침](https://docs.github.com/en/actions/reference/security/secure-use)

## W. 배포 커밋을 선택한다

```bash
git fetch origin main --tags
sha=$(git rev-parse origin/main)
gh run list --commit "$sha" --event push
git tag --list
```

게시 대상 main 커밋과 Tests 성공 기록이 일치하는지, 새 버전명이 기존 태그와 충돌하지 않는지 확인한다.

## X. 릴리스를 게시한다

GitHub의 Releases → Draft a new release에서 새 버전명과 검증한 커밋을 지정한다. 변경점, 호환성, 기본값과 제한 사항을 작성한다. 대상 커밋을 확인한 뒤 정식 릴리스로 게시한다. 기존 태그는 이동하지 않는다. [GitHub 릴리스 관리](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)

## Y. 게시된 소스에서 재검증한다

릴리스의 Source code (zip)을 빈 폴더에 풀고 D절과 O절을 실행한다. 커밋, Actions 링크, 소스 다운로드 주소 및 결과를 기록한다.

## Z. 후속 관리

문제 제보는 [보안 정책](../SECURITY.md)을 따른다. 다음 버전에서는 실제 제보를 합성 예제로 바꾸고 재현 테스트를 추가한다. [후속 프롬프트](PROMPTS.ko.md)에서 반복 점검 방법을 선택할 수 있다.
