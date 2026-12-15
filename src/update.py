#########################
### My Trading Log 갱신 (GitHub Actions 매시 30분) ###
#########################
# 매매일기·매매일지 DB는 읽기만 한다 → 보유주식·요약·차트·분석 섹션만 다시 계산해서 덮어쓴다.
# NOTION_TOKEN이 없으면 data/ 의 예시 매매로 계산만 하고 차트를 out/ 에 저장한다 (Colab 테스트용).

import os, re, html
import pandas as pd, requests
import xml.etree.ElementTree as ET
from urllib.parse import quote
from config import *
import notion as N, market, portfolio as P, charts, github_chart as G, ai

### 0. 표기 도우미
won  = lambda v: f"{v:,.0f}원"
sw   = lambda v: f"{v:+,.0f}원"
sp   = lambda v: f"{v:+.2f}%"
updn = lambda v: "red" if v >= 0 else "blue"                    # 한국식: 상승 빨강, 하락 파랑
G_   = lambda t: N.rt(t, color="gray")
NEWS_Q = {"005935": "삼성전자", "102110": "코스피200", "360750": "미국 증시 S&P500", "367380": "나스닥 증시", "SCHD": "SCHD 배당 ETF"}

### 1. 노션에서 매매일기·매매일지 읽기 (읽기 전용)
def read_notion(page):
    dbs = N.child_dbs(page)
    for k in ("diary", "trade"):
        if DB[k] not in dbs: raise SystemExit(f"❌ '{DB[k]}' 데이터베이스가 없음 → Setup 워크플로를 먼저 실행하세요")
    D = sorted([dict(id=p["id"], 날짜=N.val(p, "날짜") or "", 제목=N.val(p, "제목") or "", 내용=N.val(p, "내용") or "")
                for p in N.query(dbs[DB["diary"]])], key=lambda d: d["날짜"])
    rows = []
    for p in N.query(dbs[DB["trade"]]):
        r = {k: N.val(p, k) for k in ["날짜", "종목이름", "티커", "매수/매도", "수량", "단가", "분류", "사유"]}
        r["일기"] = (N.val(p, DB["diary"]) or [None])[0]
        if not all(r[k] for k in ["날짜", "종목이름", "티커", "수량", "분류"]):
            print(f"⚠️ 빈 칸이 있는 매매기록은 건너뜀: {r}"); continue
        r["티커"] = r["티커"].strip().upper(); r["티커"] = r["티커"].zfill(6) if r["티커"].isdigit() else r["티커"]
        r["매수/매도"] = r["매수/매도"] or "매수"; r["사유"] = r["사유"] or ""
        rows.append(r)
    return dbs, D, rows

def diary_trades(T, D, d):                                        # 일기에 연결된 매매 (연결이 없으면 날짜로 추정)
    if "일기" in T and d.get("id") and (T["일기"] == d["id"]).any(): return T[T["일기"] == d["id"]]
    prev = max([x["날짜"] for x in D if x["날짜"] < d["날짜"]] or ["1900-01-01"])
    t = T[(T["날짜"] > pd.Timestamp(prev)) & (T["날짜"] <= pd.Timestamp(d["날짜"]))]
    return t[t["일기"].isna()] if "일기" in t else t

### 2. 계산
def compute(rows):
    T = P.trades_df(rows); today = now_kst().date()
    M = market.load(T, T["날짜"].min() - pd.Timedelta(days=15))
    auto = T["단가"].isna()                                       # 단가를 비워 둔 매매 → 그날 종가(해외는 원화 환산)로 계산
    for i in T.index[auto]:
        T.loc[i, "단가"] = round(float(M["px"][T.loc[i, "티커"]].loc[P.on_idx(T.loc[i, "날짜"], M["idx"])]), 2)
        print(f"ℹ️ 단가 자동: {T.loc[i, '날짜']:%Y-%m-%d} {T.loc[i, '종목이름']} → {T.loc[i, '단가']:,.2f}원")
    T = T[T["단가"].notna()].copy(); T["금액"] = T["수량"] * T["단가"]; T["자동단가"] = auto
    M["px"] = M["px"].ffill()
    H = P.holdings(T, M["px"].iloc[-1]); S = P.summary(H)
    C, by_cat = P.curve(T, M["px"], M["idx"])
    B = pd.DataFrame({n: P.bench_curve(T, M["bench"][n], M["idx"]) for n in M["bench"]})
    R, nxt = P.rebalance(H, T["날짜"].min(), today)
    M["held"] = set(H["티커"]); RK, corr = P.risk(C, M)
    g = P.goal(T, H, today); MC = None
    try:                                                          # 몬테카를로: 국내/해외 비중대로 지수 월수익률을 섞음
        mret = market.monthly_returns(MC_START)
        dom = H[H["분류"].isin(["국내종목", "국내ETF"])]["평가금액"].sum() / S["평가"]
        us = [n for n in mret if n != "코스피200"]
        w = ({"코스피200": dom} if "코스피200" in mret else {}) | {n: (1 - dom) / len(us) for n in us}
        if len(mret) >= 24 and w: MC = P.montecarlo(mret, w, S["평가"], max(g["monthly"], 0))
    except Exception as e: print(f"⚠️ 몬테카를로 건너뜀: {e}")
    return dict(T=T, M=M, H=H, S=S, C=C, by_cat=by_cat, B=B, R=R, nxt=nxt, today=today, RK=RK, corr=corr, MC=MC,
                goal=g, stop=P.stop_monitor(T, H, M), fx=P.fx_effect(T, H, M["fx"]))

def news(H, n=2):                                                  # 구글 뉴스 RSS (키 불필요), 종목당 최근 2건
    out = []
    for h in H.to_dict("records"):
        q = NEWS_Q.get(h["티커"], h["종목이름"])
        try:
            x = requests.get(f"https://news.google.com/rss/search?q={quote(q)}+when:7d&hl=ko&gl=KR&ceid=KR:ko", timeout=15)
            items = ET.fromstring(x.content).findall(".//item")[:n]
        except Exception as e:
            print(f"⚠️ 뉴스 조회 실패 ({q}): {e}"); items = []
        for it in items:
            title = html.unescape(it.findtext("title", "")); src = it.findtext("source", "")
            title = re.sub(rf"\s*-\s*{re.escape(src)}$", "", title) if src else title
            day = pd.to_datetime(it.findtext("pubDate", ""), errors="coerce")
            out.append((h["종목이름"], title, it.findtext("link", ""), src, "" if pd.isna(day) else day.tz_convert(KST).strftime("%m/%d")))
    return out

### 3. 섹션별 블록 만들기
def trade_table(t):
    rows = [["날짜", "종목이름", "티커", "매수/매도", "수량", "단가", "분류", "사유"]]
    for r in t.to_dict("records"):
        rows.append([f"{r['날짜']:%Y-%m-%d}", r["종목이름"], r["티커"], N.rt(r["매수/매도"], True, "red" if r["부호"] > 0 else "blue"),
                     f"{r['수량']:,.0f}", won(r["단가"]) + ("*" if r.get("자동단가") else ""), r["분류"], r["사유"]])
    return N.table(rows)

def diary_blocks(d, t, h=N.para):
    return [h([N.rt(f"🗓️ {d['날짜']}  ", True), N.rt(d["제목"], True)]), N.quote(d["내용"][:1900])] + ([trade_table(t)] if len(t) else [])

def build(R, img, D, news_items):
    H, S, T, g, fx = R["H"], R["S"], R["T"], R["goal"], R["fx"]
    last_C = R["C"]["손익률"].iloc[-1]; rel = {n: last_C - R["B"][n].iloc[-1] for n in R["B"]}
    B = {}
    # 📝 매매일기 (최근 1개만)
    B["diary"] = (diary_blocks(D[-1], diary_trades(T, D, D[-1])) + [N.para(G_(f"👉 매매일기 {len(D)}개 전체는 아래 '{MORE_TITLE}'에 최신순으로 정리됨"))]
                  if D else [N.para("매매일기 없음")])
    # 📦 보유주식
    rows = [["종목이름", "티커", "평가금액", "수익", "수익률", "보유수량", "매입가", "평가단가", "분류"]]
    for h in H.to_dict("records"):
        rows.append([N.rt(h["종목이름"], True), h["티커"], won(h["평가금액"]), N.rt(sw(h["수익"]), color=updn(h["수익"])),
                     N.rt(sp(h["수익률"]), True, updn(h["수익률"])), f"{h['보유수량']:,.0f}", won(h["매입가"]), won(h["평가단가"]), h["분류"]])
    rows.append([N.rt("합계", True), "", N.rt(won(S["평가"]), True), N.rt(sw(S["수익"]), True, updn(S["수익"])),
                 N.rt(sp(S["수익률"]), True, updn(S["수익률"])), "", N.rt(f"매입 {won(S['매입'])}", color="gray"), "", ""])
    note = "매입가 = 매수 당시 1주 평균단가 · 평가단가 = 지금 조회된 1주 가격 (해외 종목은 원/달러 환율로 환산)"
    if R["T"]["자동단가"].any(): note += " · 단가를 비워 둔 매매는 그날 종가로 계산(*)"
    if R["M"]["fails"]: note += f" · ⚠️ 시세 조회 실패: {', '.join(R['M']['fails'])} (매매 단가로 대신 계산)"
    B["hold"] = [N.table(rows), N.para(G_(note))]
    # 🥧 분류별 비율
    top = H.groupby("분류")["평가금액"].sum().sort_values(ascending=False)
    B["alloc"] = ([N.image(img["allocation"])] if img.get("allocation") else []) + [
        N.para(G_(f"가장 큰 비중은 {top.index[0]} {top.iloc[0] / top.sum() * 100:.1f}% · 평가금액 0원인 분류는 차트에서 제외"))]
    # 📈 수익률 분석
    vs = [N.rt("같은 날 같은 금액을 지수에 넣었을 때와 비교: ", True)]
    for n, v in rel.items(): vs += [N.rt(f"{n} 대비 "), N.rt(f"{v:+.1f}%p", True, updn(v)), N.rt("  ")]
    B["perf"] = ([N.image(img["performance"])] if img.get("performance") else []) + [N.para(*vs)] + \
                ([N.image(img["stocks"])] if img.get("stocks") else []) + \
                [N.para(G_("누적 손익률 = (평가금액 + 매도금액 − 매수금액) ÷ 누적 매수금액 · 해외 지수는 원화로 환산해 환율 효과까지 같은 조건으로 비교"))]
    # 🛡️ 위험 분석
    RK = R["RK"]; cols = list(RK)
    f2 = lambda v, fmt: "—" if v != v else fmt.format(v)
    rows = [["지표"] + cols,
            ["기간 수익률 (TWR)"] + [f2(RK[c]["TWR"], "{:+.2f}%") for c in cols],
            ["연환산 수익률"] + [f2(RK[c]["연환산"], "{:+.1f}%") for c in cols],
            ["변동성 (연)"] + [f2(RK[c]["변동성"], "{:.1f}%") for c in cols],
            ["최대낙폭 (MDD)"] + [N.rt(f2(RK[c]["MDD"], "{:.1f}%"), c == cols[0], "blue") for c in cols],
            ["샤프지수"] + [f2(RK[c]["샤프"], "{:.2f}") for c in cols],
            ["베타 (코스피200=1)"] + [f2(RK[c]["베타"], "{:.2f}") for c in cols]]
    me = RK.get("내 포트폴리오")
    B["risk"] = ([N.image(img["risk"])] if img.get("risk") else []) + [N.table(rows)] + ([N.para(
        N.rt("기준가 ", True), f"1,000 → {me['nav'].iloc[-1]:,.1f} (입출금 효과를 뺀 펀드식 기준가)  ·  ",
        N.rt("해석 ", True), ("변동성이 코스피200보다 낮아 분산 효과가 나타나는 중" if "코스피200" in RK and me["변동성"] < RK["코스피200"]["변동성"]
                             else "변동성이 지수 이상 → 개별 종목·환율 노출 점검 필요"))] if me else []) + [
        N.para(G_(f"TWR = 매일 (평가금액 − 그날 순입금) ÷ 전날 평가금액을 곱해 현금흐름 효과 제거 · 샤프 = (연환산 − 무위험 {RF * 100:.1f}%) ÷ 변동성 · 기간이 짧아 연환산 지표는 참고용"))]
    # 🎯 목표와 72의 법칙
    dbl = (f"→ 이 속도면 약 {g['double']:.1f}년마다 자산 2배" if g["double"] == g["double"] else "→ 아직 마이너스라 2배 기간 계산 불가 (적립식은 시간이 무기)")
    B["goal"] = [N.para(N.rt("목표: 연 10% 복리 ", True), f"→ 72 ÷ 10 = {g['goal_double']:.1f}년마다 자산 2배"),
                 N.para(N.rt("현재 연환산 수익률(XIRR) ", True), N.rt(sp(g["xirr"]), True, updn(g["xirr"])), f" {dbl}"),
                 N.para(f"투자 {g['months']:.1f}개월째 · 월평균 {won(g['monthly'])}씩 적립 중 → 같은 금액을 연 10%로 계속 모으면"),
                 N.table([["기간", "넣은 원금", "연 10% 복리 예상", "원금 대비"]] +
                         [[f"{y}년", won(g["monthly"] * 12 * y), N.rt(won(g[f"fv{y}"]), True), f"{g[f'fv{y}'] / (g['monthly'] * 12 * y):.1f}배"] for y in (10, 20, 30)]),
                 N.para(G_("※ XIRR은 매달 넣은 돈의 시점까지 반영한 연 수익률임 · 투자 기간이 짧을수록 변동이 큼"))]
    # 🎲 몬테카를로
    MC = R["MC"]
    if MC:
        p = MC["pct"]; rows = [["기간", "넣은 원금", "비관 (하위 10%)", "보통 (중앙값)", "낙관 (상위 10%)", "연 10% 목표"]]
        for y in (10, 20, 30):
            q = p.loc[y]; rows.append([f"{y}년 뒤", won(MC["principal"].loc[y]), won(q.p10), N.rt(won(q.p50), True), won(q.p90), won(MC["goal"].loc[y])])
        B["mc"] = ([N.image(img["montecarlo"])] if img.get("montecarlo") else []) + [N.table(rows), N.para(
            N.rt("30년 뒤 목표(연 10%) 달성 확률 ", True), N.rt(f"{MC['p_goal']:.1f}%", True, "red"),
            "  ·  ", N.rt("원금보다 적을 확률 ", True), N.rt(f"{MC['p_loss']:.1f}%", True, "blue")),
            N.para(G_(f"현재 평가금액 {won(R['S']['평가'])}에서 시작해 매달 {won(g['monthly'])}씩 넣는다고 가정 · 국내/해외 비중대로 섞은 지수의 과거 월수익률 {MC['hist']['months']}개월"
                      f"(연평균 {MC['hist']['mean']:.1f}%, 변동성 {MC['hist']['vol']:.1f}%)을 무작위 복원추출해 {MC_PATHS:,}가지 미래를 만든 결과"))]
    else: B["mc"] = [N.para("과거 시세 조회 실패 → 이번 실행은 시뮬레이션 생략")]
    # ⚖️ 리밸런싱 체크
    rows = [["분류", "현재 비중", "목표 비중", "차이", "목표까지 조정", "상태"]]
    for r in R["R"].to_dict("records"):
        rows.append([r["분류"], f"{r['현재']:.1f}%", f"{r['목표']}%", N.rt(f"{r['차이']:+.1f}%p", color=updn(r["차이"])),
                     f"{'매수' if r['조정'] > 0 else '매도'} {abs(r['조정']):,.0f}원",
                     N.rt("⚠️ 조정 필요" if r["필요"] else "✅ 유지", True, "orange" if r["필요"] else "green")])
    B["rebal"] = [N.table(rows), N.para(G_(f"원칙: 목표 ±{REBAL_BAND}%p를 벗어나면 조정 · {REBAL_MONTHS}개월마다 점검 · 다음 정기 점검일 {R['nxt']:%Y-%m-%d} · 매도는 리밸런싱 때만"))]
    # 🚦 손절 라인
    rows = [["종목이름", "분류", "내 수익률", "같은 기간 지수", "지수 대비", "상태"]]
    for r in R["stop"].to_dict("records"):
        ex = r["초과"]; ok = ex is not None and ex == ex
        rows.append([r["종목이름"], r["분류"], N.rt(sp(r["수익률"]), color=updn(r["수익률"])),
                     f"{r.get('지수명', '')} {sp(r['지수'])}" if ok else "—", N.rt(f"{ex:+.1f}%p", True, updn(ex)) if ok else "—", N.rt(r["상태"], True)])
    B["stop"] = [N.table(rows), N.para(G_(f"원칙: 3대 지수 ETF는 손절 없이 장기보유 · 개별 종목은 같은 날 같은 금액을 지수에 넣은 경우보다 {STOP_WARN}%p면 주의, {STOP_CUT}%p면 손절 검토"))]
    # 🌏 환율 효과
    if fx:
        B["fx"] = [N.table([["항목", "값"], ["평균 매수 환율", f"{fx['평균환율']:,.1f}원"], ["현재 환율", f"{fx['현재환율']:,.1f}원"],
                            ["환율 변화", N.rt(sp(fx["환율변화"]), True, updn(fx["환율변화"]))],
                            ["해외 노출 자산 평가금액", won(fx["평가"])], ["해외 노출 자산 총수익", N.rt(sw(fx["수익"]), True, updn(fx["수익"]))],
                            ["├ 가격(지수) 효과", N.rt(sw(fx["가격효과"]), color=updn(fx["가격효과"]))],
                            ["└ 환율 효과", N.rt(sw(fx["환율효과"]), color=updn(fx["환율효과"]))]]),
                   N.para(G_("환헤지가 없는 미국 ETF·주식 수익 ≈ 지수(가격) 수익 + 환율 변화 · 환율이 오르면(원화 약세) 같은 지수 수익에도 원화 수익이 커짐"))]
    else: B["fx"] = [N.para("해외 노출 자산 없음")]
    # 🤖 자동 진단 리포트 (규칙 기반)
    best, worst = H.loc[H["수익률"].idxmax()], H.loc[H["수익률"].idxmin()]
    lines = [[N.rt("총평  ", True), f"총평가 {won(S['평가'])}, 총수익 ", N.rt(f"{sw(S['수익'])} ({sp(S['수익률'])})", True, updn(S["수익"]))]]
    if rel:
        k = max(rel, key=rel.get); j = min(rel, key=rel.get)
        lines.append([N.rt("지수 비교  ", True), f"{k}보다 {rel[k]:+.1f}%p, {j}보다 {rel[j]:+.1f}%p → " +
                      ("모든 지수보다 앞서는 중" if rel[j] >= 0 else f"{k}보다는 낫지만 {j}보다 뒤처짐 → 목표 비중대로 지수 적립 유지" if rel[k] >= 0
                       else "모든 지수보다 뒤처짐 → 개별 종목 비중과 손절 라인 점검") ])
    lines.append([N.rt("종목  ", True), f"최고 {best['종목이름']} ", N.rt(sp(best["수익률"]), True, updn(best["수익률"])),
                  f" · 최저 {worst['종목이름']} ", N.rt(sp(worst["수익률"]), True, updn(worst["수익률"]))])
    if fx: lines.append([N.rt("환율  ", True), f"해외자산 수익 중 환율 효과 {sw(fx['환율효과'])} (평균 매수 {fx['평균환율']:,.0f}원 → 현재 {fx['현재환율']:,.0f}원)"])
    need = R["R"][R["R"]["필요"]]
    lines.append([N.rt("리밸런싱  ", True), ("조정 필요: " + ", ".join(f"{r['분류']} {r['차이']:+.1f}%p" for r in need.to_dict("records")))
                  if len(need) else f"모든 분류가 목표 ±{REBAL_BAND}%p 안 → 유지 (다음 점검 {R['nxt']:%m/%d})"])
    warn = R["stop"][R["stop"]["상태"].str.contains("🟡|🔴")]
    lines.append([N.rt("손절 라인  ", True), ("확인 필요: " + ", ".join(f"{r['종목이름']} {r['상태']}" for r in warn.to_dict("records")))
                  if len(warn) else "개별 종목 모두 정상 범위"])
    nm = (pd.Timestamp(R["today"]) + pd.offsets.MonthBegin(1)); nm = nm + pd.offsets.BDay(0)
    lines.append([N.rt("다음 할 일  ", True), f"{nm.year}년 {nm.month}월 첫 영업일 정기 적립 (월평균 {won(g['monthly'])}) · 원칙대로 분할·장기·분산"])
    rule = [N.bullet(*l) for l in lines]
    data = dict(기준시각=now_kst().strftime("%Y-%m-%d %H:%M"), 총평가=round(S["평가"]), 총수익=round(S["수익"]), 총수익률=round(S["수익률"], 2),
                지수대비_pp={k: round(v, 2) for k, v in rel.items()}, 종목별수익률={h["종목이름"]: round(h["수익률"], 2) for h in H.to_dict("records")},
                위험={k: {m: round(v[m], 2) for m in ["TWR", "변동성", "MDD", "샤프", "베타"] if v[m] == v[m]} for k, v in R["RK"].items()},
                환율효과=({k: round(v, 1) for k, v in fx.items()} if fx else None), 리밸런싱=R["R"][["분류", "현재", "목표", "필요"]].round(1).to_dict("records"),
                손절점검={r["종목이름"]: r["상태"] for r in R["stop"].to_dict("records")}, XIRR=round(g["xirr"], 2), 월평균적립=round(g["monthly"]),
                몬테카를로=(dict(목표달성확률=round(R["MC"]["p_goal"], 1), 원금손실확률=round(R["MC"]["p_loss"], 1)) if R["MC"] else None))
    got = ai.report(data)
    if got: B["report"] = [N.callout("🧠", got[0]), N.para(N.rt("근거 지표", True))] + rule + [
        N.para(G_(f"AI({got[1]})가 계산된 지표(JSON)만 근거로 매시간 새로 작성함 · 근거 지표는 투자 원칙 규칙 엔진의 결과임 · 투자 권유가 아닌 개인 기록용"))]
    else:   B["report"] = rule + [N.para(G_("투자 원칙(규칙 엔진)으로 숫자를 해석해 매시간 자동 작성함 · GEMINI_API_KEY 등록 시 AI 코멘트가 함께 표시됨"))]
    # 📰 보유종목 뉴스
    B["news"] = [N.bullet(N.rt(f"[{n}] ", True), N.rt(t, link=u or None), G_(f"  {s} {d}")) for n, t, u, s, d in news_items] \
                or [N.para("최근 7일 뉴스 조회 실패")]
    B["news"].append(N.para(G_("출처: Google 뉴스 RSS · 최근 7일 · 종목(지수)별 2건")))
    # ── 추가 블록 5개로 묶기 (블록마다 Roles + 핵심은 본문, 계산 방법·세부는 토글) ──
    why  = lambda k: N.callout("💡", N.rt("Roles  ", True), ROLES[k])
    how  = lambda title, items: N.toggle(N.rt(title, True), [N.bullet(x) for x in items])
    out  = {k: B[k] for k in ["diary", "hold", "alloc"]}
    out["b1"] = [why("b1")] + B["perf"][:-1] + [N.h3("🌏 환율 효과 분리 (해외 노출 자산)")] + (B["fx"][:-1] if fx else B["fx"]) + [how("📐 계산 방법", [
        "누적 손익률 = (평가금액 + 매도금액 − 매수금액) ÷ 누적 매수금액",
        "지수 비교: 내가 매매한 날짜·금액 그대로 지수를 샀다고 가정한 가상 포트폴리오와 비교 (해외 지수는 원화 환산)",
        "환율 효과 = 해외 노출 자산 평가금액 × (1 − 평균 매수환율 ÷ 현재 환율), 평균 매수환율은 원화 금액 가중 조화평균",
        "가격(지수) 효과 = 해외 노출 자산 총수익 − 환율 효과"])]
    out["b2"] = [why("b2")] + B["risk"][:-1] + [how("📐 계산 방법", [
        "기준가(TWR): 매일 (평가금액 − 그날 순입금) ÷ 전날 평가금액 으로 수익률을 구해 곱함 → 적립식 입금 효과 제거, 1,000에서 시작",
        "최대낙폭(MDD) = 기준가가 직전 최고점 대비 가장 많이 떨어진 비율",
        f"변동성 = 일수익률 표준편차 × √252 · 샤프 = (연환산 수익률 − 무위험 {RF * 100:.1f}%) ÷ 변동성",
        "베타 = Cov(내 수익률, 코스피200) ÷ Var(코스피200) · 상관관계 = 보유종목 일수익률의 피어슨 상관계수",
        "투자 기간이 짧아 연환산 지표는 참고용"])]
    out["b3"] = [why("b3"), N.h3(f"리밸런싱 — 목표 비중 ±{REBAL_BAND}%p · {REBAL_MONTHS}개월마다 점검")] + B["rebal"] + \
                [N.h3(f"손절 라인 — 지수 대비 {STOP_WARN}%p 주의 · {STOP_CUT}%p 손절 검토")] + B["stop"]
    dbl = (f"→ 이 속도면 약 {g['double']:.1f}년마다 자산 2배" if g["double"] == g["double"] else "→ 아직 마이너스라 2배 기간 계산 불가 (적립식은 시간이 무기)")
    MC = R["MC"]
    out["b4"] = [why("b4"), N.para(N.rt("목표  ", True), f"연 10% 복리 → 72 ÷ 10 = {g['goal_double']:.1f}년마다 자산 2배"),
                 N.para(N.rt("현재 연환산 수익률(XIRR)  ", True), N.rt(sp(g["xirr"]), True, updn(g["xirr"])), f"  {dbl}"),
                 N.para(N.rt("적립 속도  ", True), f"투자 {g['months']:.1f}개월째 · 월평균 {won(g['monthly'])}")] + \
                (B["mc"][:-1] if MC else B["mc"]) + [how("📐 계산 방법", [
        "XIRR: 매달 넣은 날짜·금액과 현재 평가금액으로 순현재가치가 0이 되는 연 수익률을 이분법으로 계산",
        f"연 10% 복리로 계속 모으면: 10년 {won(g['fv10'])} · 20년 {won(g['fv20'])} · 30년 {won(g['fv30'])} (매달 {won(g['monthly'])})",
        (f"몬테카를로: 국내/해외 비중대로 섞은 지수의 과거 월수익률 {MC['hist']['months']}개월(연평균 {MC['hist']['mean']:.1f}%, 변동성 {MC['hist']['vol']:.1f}%)을 "
         f"무작위 복원추출(부트스트랩)해 {MC_PATHS:,}가지 미래를 만들고 분위수(10·25·50·75·90%)를 계산" if MC else "몬테카를로: 과거 시세를 불러오지 못해 이번 실행은 생략"),
        "과거 수익률이 미래를 보장하지 않음 · 개인 기록용"])]
    out["b5"] = [why("b5")] + B["report"] + [N.toggle(N.rt("📰 보유종목 관련 뉴스 (최근 7일, 종목별 2건)", True), B["news"])]
    return out

### 4. 보유주식 데이터베이스: 없으면 만들고, 열을 확인·보충하고, 행을 갱신
HOLD_PROPS = {"티커": {"rich_text": {}}, "평가금액": {"number": {"format": "won"}}, "수익": {"number": {"format": "won"}},
              "수익률": {"number": {"format": "percent"}}, "보유수량": {"number": {"format": "number"}},
              "매입가": {"number": {"format": "won"}}, "평가단가": {"number": {"format": "won"}},
              "분류": {"select": {"options": [{"name": c, "color": col} for c, col in zip(CATS, ["blue", "orange", "green", "yellow", "pink"])]}}}

def sync_hold_db(page, dbs, H):
    dbid = dbs.get(DB["hold"])
    if not dbid:
        dbid = N.req("POST", "/databases", {"parent": {"type": "page_id", "page_id": page}, "is_inline": True,
                     "title": [N.rt(DB["hold"])], "icon": {"type": "emoji", "emoji": "📦"},
                     "properties": {"종목이름": {"title": {}}, **HOLD_PROPS}})["id"]
        print("🆕 보유주식 데이터베이스 생성")
    props = N.req("GET", f"/databases/{dbid}")["properties"]              # 만든 뒤 열 확인 → 빠진 열 보충
    fix = {k: v for k, v in HOLD_PROPS.items() if k not in props}
    title = next(k for k, v in props.items() if v["type"] == "title")
    if title != "종목이름": fix[title] = {"name": "종목이름"}                   # 기본 제목 열 이름을 '종목이름'으로
    if fix: N.req("PATCH", f"/databases/{dbid}", {"properties": fix}); print(f"🔧 보유주식 열 보충: {list(fix)}")
    old = {N.val(p, "티커"): p["id"] for p in N.query(dbid)}
    for h in H.to_dict("records"):
        pr = {"종목이름": {"title": [N.rt(h["종목이름"])]}, "티커": {"rich_text": [N.rt(h["티커"])]},
              "평가금액": {"number": round(h["평가금액"])}, "수익": {"number": round(h["수익"])},
              "수익률": {"number": round(h["수익률"] / 100, 4)}, "보유수량": {"number": h["보유수량"]},
              "매입가": {"number": round(h["매입가"], 2)}, "평가단가": {"number": round(h["평가단가"], 2)}, "분류": {"select": {"name": h["분류"]}}}
        if h["티커"] in old: N.req("PATCH", f"/pages/{old.pop(h['티커'])}", {"properties": pr})
        else:                N.req("POST", "/pages", {"parent": {"database_id": dbid}, "properties": pr})
    for pid in old.values(): N.req("PATCH", f"/pages/{pid}", {"archived": True})   # 다 판 종목은 제거

### 5. 실행
def main():
    stamp = now_kst().strftime("%Y-%m-%d %H:%M")
    local = not os.getenv("NOTION_TOKEN")
    if local:                                                        # 로컬/Colab 테스트: data/ 예시로 계산만
        import plan
        rows, M0 = plan.trades(); D = plan.diaries(rows, M0)
    else:
        page = N.find_page(PAGE_TITLE); dbs, D, rows = read_notion(page)
    if not rows: raise SystemExit("❌ 매매일지가 비어 있음")
    R = compute(rows)
    H, S, C = R["H"], R["S"], R["C"]
    print(f"✅ {stamp} 총평가 {won(S['평가'])} · 총수익 {sw(S['수익'])} ({sp(S['수익률'])}) · 보유 {len(H)}종목")
    print(H[["종목이름", "보유수량", "매입가", "평가단가", "평가금액", "수익률"]].round(2).to_string(index=False))

    names = dict(zip(H["티커"], H["종목이름"]))
    png = {"allocation": charts.alloc(H, stamp), "performance": charts.performance(C, R["B"], R["by_cat"], stamp),
           "risk": charts.risk(R["RK"], R["corr"], names, stamp), **({"montecarlo": charts.montecarlo(R["MC"], stamp)} if R["MC"] else {}),
           "stocks": charts.stocks(H, R["T"], R["M"]["fx"], R["fx"], stamp), "cover": charts.cover(S, C, stamp)}
    img = {k: G.push(f"{k}.png", v, stamp) for k, v in png.items()}
    if local: print(f"🖼️ 차트 미리보기: {os.path.abspath(OUT_DIR)}"); return R

    # 맨 위 두 줄 (작성일자 / 총평가금액·총수익·총수익률)
    kids = N.children(page)
    top = [N.para(N.rt("📅 작성일자  ", True), f"{stamp} (KST)", G_("  · 매시 30분 자동 갱신")),
           N.para(N.rt("💰 총평가금액 ", True), won(S["평가"]), N.rt("   ·   총수익 ", True), N.rt(sw(S["수익"]), True, updn(S["수익"])),
                  N.rt("   ·   총수익률 ", True), N.rt(sp(S["수익률"]), True, updn(S["수익률"])))]
    for pre, want in zip(["📅 작성일자", "💰 총평가"], top):            # 위치가 아니라 내용으로 찾음 → 위에 다른 줄을 추가해도 안전
        b = next((b for b in kids[:10] if b["type"] == "paragraph" and N.plain(b).startswith(pre)), None)
        if b: N.sync_blocks(page, [b], [want], None)
        else: print(f"⚠️ '{pre}' 줄을 못 찾아 요약을 건너뜀")

    T = R["T"]
    B = build(R, img, D, news(H))
    for k in ORDER:
        N.sync_section(page, SEC[k], B[k]); print(f"  · {SEC[k]} 갱신")

    more = N.child_page(page, MORE_TITLE)                            # 매매일기 more: 최신순 전체
    if more:
        want = []
        for d in reversed(D): want += diary_blocks(d, diary_trades(T, D, d), N.h3) + [N.divider()]
        N.sync_blocks(more, N.children(more), want, None); print(f"  · {MORE_TITLE} 갱신 ({len(D)}개)")

    sync_hold_db(page, dbs, H); print("  · 보유주식 데이터베이스 갱신")
    if img.get("cover"): N.req("PATCH", f"/pages/{page}", {"cover": {"type": "external", "external": {"url": img["cover"]}}})
    print("🎉 완료")
    return R

if __name__ == "__main__":
    main()
