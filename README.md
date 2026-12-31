# Webflow Sentry

**한국어** · [English](README.en.md) · [![Tests](https://github.com/NullBins/wf-sentry/actions/workflows/test.yml/badge.svg)](https://github.com/NullBins/wf-sentry/actions/workflows/test.yml) · [Releases](https://github.com/NullBins/wf-sentry/releases)

**Offline HTTP & network flow review** · Python 3.12 · MIT

Nginx의 웹 응답과 AWS VPC의 흐름 거부 기록이 같은 시간대에 늘었는지 살펴보는 로컬 분석 도구입니다. 별도 서버, 패키지 설치, 클라우드 인증 없이 합성 예제로 시작합니다. Webflow 및 Sentry 사와 관계없는 독립 프로젝트입니다.

![합성 데이터로 생성한 웹 및 네트워크 활동 보고서](docs/demo.png)

[한국어 A–Z 가이드](docs/GUIDE.ko.md) · [후속 작업 프롬프트](docs/PROMPTS.ko.md) · [보안 정책](SECURITY.md) · [기여](CONTRIBUTING.md)

## Quick start

릴리스의 Source code (zip)을 풀고 프로젝트 루트에서 실행합니다. Linux, macOS 또는 Windows WSL의 Bash와 Python 3.12를 기준으로 합니다.

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --minutes 10 > demo.html
python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --minutes 5 --format json
```

demo.html을 브라우저에서 엽니다. 웹 501건, 401·403·429 합계 74건, 거부 66행, 기준 동시 도달 3구간이 표시됩니다. 표 필터로 동시 도달과 수집 상태 확인 구간을 골라 보세요. 그래프와 요약은 항상 전체를 표시합니다.

## 분석 구간 선택

`--minutes 5`가 기본이며 `--minutes 10`도 지원합니다. HTML에서는 처음 열리는 보기를 지정합니다. **분석 구간**에서 5분과 10분을 전환하면 그래프, 요약, 표가 함께 바뀝니다. 구간마다 필터가 별도로 유지됩니다. 인쇄에는 현재 구간의 전체 행이 나옵니다.

|합성 예제|전체 구간|두 기준에 모두 도달한 구간 시작 시각 (UTC)|
|---|---:|---|
|5분|24|09:55, 10:00, 10:05|
|10분|12|09:50, 10:00, 10:30|

웹과 네트워크의 기준값은 구간 길이에 따라 자동으로 바뀌지 않습니다. 각 구간에서 건수를 합산한 뒤 판단합니다.

**공유 시 주의** — HTML에는 가능한 두 보기의 집계가 모두 들어 있습니다. 10분 집계만 필요하면 `--minutes 10 --format json`으로 출력하세요.

## Data contract

- 웹은 time(초 단위 ISO 8601, 시간대 필수), status(100~599 정수)만 가진 JSON Lines입니다. [Nginx 예시](examples/nginx.conf.example)를 참고하세요.
- 네트워크는 [AWS 기본 형식](https://docs.aws.amazon.com/vpc/latest/userguide/flow-log-records.html)의 v2 공백 구분 14열 평문입니다. 압축 및 사용자 지정 형식은 지원하지 않습니다.
- UTC 5분 또는 10분 단위로 웹 401·403·429 합계와 REJECT 레코드 수를 비교합니다. 기본 기준은 각각 5이며 --web-min 및 --flow-min 으로 변경합니다. 5xx는 별도 집계합니다. 시간대는 각 레코드의 시작 시각 기준입니다.
- 각 파일은 UTF-8, 행당 4,096바이트, 최대 100,000행 및 32 MiB입니다. 합친 시간 범위는 빈 구간 포함 최대 24시간 분량입니다. 5분은 288개, 10분은 144개까지 허용하며 다른 보기만 한도를 넘으면 해당 보기만 생략합니다. 성공은 코드 0, 잘못된 데이터는 코드 2와 고정 오류 메시지를 반환합니다.
- 원본에 IP 및 계정 정보가 있을 수 있습니다. 입력 파일과 실제 보고서를 공개 저장소에 추가하지 마세요. 집계값도 민감할 수 있습니다. 결과는 침해 여부나 트래픽의 동일성을 판정하지 않습니다.

## Reproducibility

`python3 examples/generate.py`는 예제 두 파일을 합성 데이터로 덮어씁니다. 실데이터는 반드시 예제 경로 외부에 보관하세요. CI는 합성 데이터로만 테스트합니다.
