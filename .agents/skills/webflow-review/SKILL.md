---
name: webflow-review
description: Webflow Sentry의 검토된 합성 Nginx·VPC 예제를 재현하고 배포 전 집계 규약을 확인한다. 실로그, 네트워크 접속, 원격 배포에는 사용하지 않는다.
---

1. 검토한 프로젝트 루트인지 확인한다. 테스트 코드도 실행 권한을 갖는다. 신뢰하지 않는 변경이 있으면 실행을 보류한다.
2. python3 -B -m unittest discover -s tests -v 를 실행한다.
3. python3 -B -m sentrykit --web examples/web.jsonl --flow examples/vpc.log --format json 을 실행한다.
4. 기본값에서 requests 501, auth 74, reject 66, skip 1, both 3구간을 확인한다. 같은 분석 명령에 --web-min 10 --flow-min 10 을 추가하면 both가 1구간인지 확인한다.
5. --minutes 10만 추가한 기본 임계값의 JSON을 확인한다. 전체 12구간, both 시작 UTC 09:50, 10:00, 10:30이며 모든 총계는 5분 결과와 같아야 한다.
6. 실제 실행한 검사의 종료 코드와 관측값을 표로 쓰고 미실행을 구분한다. 입력 원문은 인용하지 않는다. 동시 도달은 인과관계가 아님을 설명한다. 외부 전송이나 원격 변경은 하지 않는다.
