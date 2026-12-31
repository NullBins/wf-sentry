"""Static UTF-8 report. Only derived timestamps, fixed labels and integers."""
from pathlib import Path

LABEL = {"both": "동시 도달", "web": "웹", "vpc": "네트워크", "none": "—"}


def graph(windows, minutes):
    height = max(4, max(max(w["auth"], w["reject"]) for w in windows))
    step = (height + 3) // 4
    width = max(960, 34 * len(windows))
    unit = (width - 50) / len(windows)
    svg = [f'<svg role="img" aria-label="{minutes}분별 웹 응답과 거부 레코드 비교" '
           f'viewBox="0 0 {width} 232" style="min-width:{width}px">']
    for k in range(5):
        y = 192 - 43*k
        svg.append(f'<path d="M32 {y} H{width}" stroke="#e2e8ed"/>'
                   f'<text x="4" y="{y+4}">{k*step}</text>')
    for i, w in enumerate(windows):
        x = round(32 + (i + .5) * unit)
        svg.append(f'<g><title>{w["utc"]} UTC · 웹 {w["auth"]} · 거부 {w["reject"]}</title>')
        if w["flag"] == "both":
            svg.append(f'<rect x="{x-unit/2}" width="{unit}" height="182" y="11" fill="#fce9c6" opacity=".6"/>')
        for key, offset, color in (("auth", -10, "#4857cd"), ("reject", 1, "#008676")):
            h = 43 * w[key] / step
            svg.append(f'<rect x="{x+offset}" y="{192-h}" height="{h}" width="9" rx="2" fill="{color}"/>')
        if unit >= 60 or i % 2 == 0:
            svg.append(f'<text text-anchor="middle" x="{x}" y="217">{w["utc"][-5:]}</text>')
        svg.append('</g>')
    return "".join(svg) + "</svg>"


def _panel(report):
    minutes = report['minutes']
    w = report["windows"]
    t = report["totals"]
    dual = sum(x["flag"] == "both" for x in w)
    cards = [
        ("웹 응답", t["requests"], f'5xx 응답 {t["server_errors"]}건'),
        ("401 · 403 · 429", t["auth"], f'웹 응답 중 {100*t["auth"]/t["requests"]:.1f}%'),
        ("VPC 거부", t["reject"], f'허용 레코드 {t["accept"]:,}건'),
        ("동시 도달 구간", dual, f'전체 {len(w)}개 구간 중'),
    ]
    tiles = "".join(f"<article>{key}<strong>{value:,}</strong><small>{sub}</small></article>"
                    for key, value, sub in cards)
    rows = []
    for x in w:
        missing = []
        if not x["requests"]:
            missing.append("웹 행 없음")
        if not (x["accept"] + x["reject"] + x["skip"] + x["idle"]):
            missing.append("VPC 행 없음")
        if x["skip"]:
            missing.append(f'누락 {x["skip"]}')
        if x["idle"]:
            missing.append(f'유휴 {x["idle"]}')
        quality = " · ".join(missing) or "—"
        rows.append(f"""<tr class="{x['flag']} {'check' if missing else ''}">
<td>{x['utc']}</td><td>{x['requests']}</td><td>{x['auth']}</td>
<td>{x['server_errors']}</td><td>{x['accept']}</td><td>{x['reject']}</td>
<td><b>{LABEL[x['flag']]}</b></td><td>{quality}</td></tr>""")
    filters = "".join(f'<input type="radio" name="filter-{minutes}" class="{key}" id="{key}-{minutes}" {attr}>'
                      f'<label for="{key}-{minutes}">{label}</label>' for key, label, attr in
                      [("all", "전체", "checked"), ("hits", "기준 도달", ""),
                       ("dual", f"동시 도달 {dual}", ""), ("quality", "수집 상태 확인", "")])
    return f"""<div class="panel" id="panel-{minutes}">
<div class="range">{w[0]['utc']} — {w[-1]['utc']} UTC · 구간 시작 시각</div>
<section>{tiles}</section>
<div class="box"><div class="intro"><h2>{minutes}분별 활동 추이</h2>
<div class="legend"><span>웹 401 · 403 · 429</span><span>VPC 거부</span><span>동시 도달</span></div></div>
<div class="scroll">{graph(w, minutes)}</div>
<p>{minutes}분 기준 &nbsp; 웹 {report['web_min']}건 이상 · VPC 거부 {report['flow_min']}건 이상 &nbsp; / &nbsp; SKIPDATA {t['skip']}행 · NODATA {t['idle']}행</p></div>
<div class="box"><h2>시간대별 기록</h2>{filters}
<div class="scroll"><table><thead><tr><th>시작 시각 (UTC)</th><th>웹 전체</th><th>401/403/429</th>
<th>5xx</th><th>허용</th><th>거부</th><th>기준 도달</th><th>수집 상태</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table><p class="empty">해당 구간이 없습니다.</p></div></div>
</div>"""


def render(report, *alternatives, limited=False):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    reports = sorted((report, *alternatives), key=lambda r: r["minutes"])
    controls = []
    for view in reports:
        m = view["minutes"]
        checked = "checked" if m == report["minutes"] else ""
        controls.append(f'<input type="radio" name="minutes" id="m{m}" {checked}>'
                        f'<label for="m{m}">{m}분</label>')
    panels = "".join(_panel(view) for view in reports)
    note = "다른 구간은 정렬 후 24시간 한도를 초과합니다." if limited else ""
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Webflow Sentry · 웹 및 네트워크 관측 보고서</title>
<style>{css}</style></head>
<body><header><div><span class="mark">∿</span> Webflow Sentry <small>OFFLINE REPORT</small></div></header>
<main><div class="intro"><h1>웹 및 네트워크 활동</h1>
<div class="switch" role="radiogroup" aria-label="분석 구간"><span>분석 구간</span>{''.join(controls)}</div></div>
{note}{panels}
<footer>VPC는 시작 시각으로 집계한 흐름 레코드 수입니다. 시간대가 겹쳐도 동일한 요청이나 침해를 의미하지 않습니다.
누락은 SKIPDATA 행 수이며 실제 손실량은 알 수 없습니다. 행이 없는 구간의 0은 관측값이 없다는 뜻입니다.</footer></main></body></html>"""
