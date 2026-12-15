#########################
### data/ 의 매매계획·매매일기 읽기 (단가는 실제 종가로 채움) ###
#########################

import os, re, math
import pandas as pd
import market, portfolio as P

ROOT = os.path.join(os.path.dirname(__file__), "..", "data")

### 1. 매매계획: 단가가 비면 그날 종가(해외는 원화 환산), 수량이 비면 금액 ÷ 단가 (최소 1주)
def trades():
    T = pd.read_csv(os.path.join(ROOT, "trades.csv"), dtype=str).fillna("")
    T["단가"] = T.get("단가", ""); T["날짜"] = pd.to_datetime(T["날짜"])
    tmp = T.assign(단가=pd.to_numeric(T["단가"], errors="coerce"), 수량="1")
    M = market.load(P.trades_df(tmp.to_dict("records")), T["날짜"].min() - pd.Timedelta(days=15))
    rows = []
    for r in T.to_dict("records"):
        px = M["px"][r["티커"]]
        price = float(r["단가"]) if r["단가"] else round(float(px.loc[P.on_idx(r["날짜"], M["idx"])]), 2)
        if not price == price: raise SystemExit(f"❌ {r['종목이름']}({r['티커']}) {r['날짜']:%Y-%m-%d} 가격을 못 구함 → trades.csv에 단가를 직접 적어 주세요")
        qty = float(r["수량"]) if r["수량"] else max(1, math.floor(float(r["금액"]) / price))
        rows.append({**{k: r[k] for k in ["날짜", "종목이름", "티커", "매수/매도", "분류", "사유"]}, "수량": qty, "단가": price})
    return rows, M

### 2. 매매일기: {투자금} {평가금} {수익률} {환율} {비중:분류} 를 그날 기준 값으로 채움
def diaries(rows, M):
    text = open(os.path.join(ROOT, "diary.md"), encoding="utf-8").read()
    T = P.trades_df(rows); C, by_cat = P.curve(T, M["px"], M["idx"])
    out = []
    for date, title, body in re.findall(r"^## (\d{4}-\d{2}-\d{2}) \| (.+?)\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M):
        d = P.on_idx(pd.Timestamp(date), M["idx"]); c = C.loc[d]
        w = by_cat.loc[d] / by_cat.loc[d].sum() * 100 if by_cat.loc[d].sum() else by_cat.loc[d] * 0
        v = {"투자금": f"{c['매수']:,.0f}원", "평가금": f"{c['평가']:,.0f}원", "수익률": f"{c['손익률']:+.2f}%",
             "환율": f"{M['fx'].loc[d]:,.1f}원"}
        body = re.sub(r"\{비중:(.+?)\}", lambda m: f"{w.get(m.group(1), 0):.1f}%", body.strip())
        out.append(dict(날짜=date, 제목=title.strip(), 내용=body.format(**v)))
    return out
