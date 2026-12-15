#########################
### 포트폴리오 계산 ###
#########################

import numpy as np, pandas as pd
from config import *

### 1. 매매일지 → 표 (매수 +, 매도 -)
def trades_df(rows):
    T = pd.DataFrame(rows)
    T["날짜"] = pd.to_datetime(T["날짜"]); T["수량"] = T["수량"].astype(float); T["단가"] = T["단가"].astype(float)
    T["부호"] = np.where(T["매수/매도"] == "매도", -1.0, 1.0)
    T["금액"] = T["수량"] * T["단가"]
    return T.sort_values(["날짜"], kind="stable").reset_index(drop=True)

on_idx = lambda d, idx: idx[min(idx.searchsorted(d), len(idx) - 1)]   # 매매일 → 가격표의 영업일

### 2. 보유주식: 매수는 가중평균 매입가, 매도는 수량만 차감 (0이면 제거)
def holdings(T, last):
    H = {}
    for r in T.to_dict("records"):
        h = H.setdefault(r["티커"], dict(종목이름=r["종목이름"], 티커=r["티커"], 분류=r["분류"], 보유수량=0.0, 매입가=0.0))
        if r["부호"] > 0:
            h["매입가"] = (h["매입가"] * h["보유수량"] + r["금액"]) / (h["보유수량"] + r["수량"]); h["보유수량"] += r["수량"]
        else:
            h["보유수량"] = max(h["보유수량"] - r["수량"], 0.0)
            if h["보유수량"] == 0: H.pop(r["티커"])
    H = pd.DataFrame(list(H.values()))
    if H.empty: return H
    H["평가단가"] = H["티커"].map(last).fillna(H["매입가"])
    H["매입금액"] = H["매입가"] * H["보유수량"]
    H["평가금액"] = H["평가단가"] * H["보유수량"]
    H["수익"]     = H["평가금액"] - H["매입금액"]
    H["수익률"]   = H["수익"] / H["매입금액"] * 100
    return H.sort_values("평가금액", ascending=False).reset_index(drop=True)

def summary(H):
    buy, val = H["매입금액"].sum(), H["평가금액"].sum()
    return dict(평가=val, 매입=buy, 수익=val - buy, 수익률=(val - buy) / buy * 100 if buy else 0.0)

### 3. 일별 곡선: 평가금액, 누적 매수·매도, 손익률 = (평가 + 매도 - 매수) / 매수
def curve(T, px, idx):
    d = T.assign(일=[on_idx(x, idx) for x in T["날짜"]])
    q = (d.assign(sq=d["수량"] * d["부호"]).pivot_table(index="일", columns="티커", values="sq", aggfunc="sum")
           .reindex(idx).fillna(0).cumsum())
    val  = (q * px[q.columns]).sum(axis=1)
    buy  = d[d.부호 > 0].groupby("일")["금액"].sum().reindex(idx).fillna(0).cumsum()
    sell = d[d.부호 < 0].groupby("일")["금액"].sum().reindex(idx).fillna(0).cumsum()
    by_cat = (q * px[q.columns]).T.groupby(d.groupby("티커")["분류"].first()).sum().T    # 분류별 평가금액
    out = pd.DataFrame(dict(평가=val, 매수=buy, 매도=sell, 순투자=buy - sell))
    out["손익률"] = np.where(buy > 0, (val + sell - buy) / buy.replace(0, np.nan) * 100, np.nan)
    return out, by_cat

def bench_curve(T, b, idx):                                     # 같은 날 같은 금액을 지수에 넣었다면?
    d = T.assign(일=[on_idx(x, idx) for x in T["날짜"]])
    units = (d["금액"] * d["부호"] / b.reindex(d["일"]).values)
    u = pd.Series(units.values, index=d["일"]).groupby(level=0).sum().reindex(idx).fillna(0).cumsum()
    buy  = d[d.부호 > 0].groupby("일")["금액"].sum().reindex(idx).fillna(0).cumsum()
    sell = d[d.부호 < 0].groupby("일")["금액"].sum().reindex(idx).fillna(0).cumsum()
    return (u * b + sell - buy) / buy.replace(0, np.nan) * 100

### 4. XIRR (돈의 흐름을 반영한 연환산 수익률)
def xirr(flows):
    t0 = flows[0][0]; ts = [((d - t0).days / 365.25, a) for d, a in flows]
    f = lambda r: sum(a / (1 + r) ** t for t, a in ts)
    lo, hi = -0.95, 20.0
    if f(lo) * f(hi) > 0: return np.nan
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(lo) * f(mid) > 0 else (lo, mid)
    return mid

def goal(T, H, today):
    flows = [(r["날짜"], -r["금액"] * r["부호"]) for r in T.to_dict("records")] + [(pd.Timestamp(today), H["평가금액"].sum())]
    r = xirr(flows)
    months = max((pd.Timestamp(today) - T["날짜"].min()).days / 30.44, 1)
    m = (T["금액"] * T["부호"]).sum() / months                    # 월평균 순투자금
    rm = (1 + GOAL_RATE) ** (1 / 12) - 1
    fv = lambda yrs: m * ((1 + rm) ** (12 * yrs) - 1) / rm          # 매월 m원씩, 연 10% 복리
    return dict(xirr=r * 100, double=72 / (r * 100) if r > 0 else np.nan, goal_double=72 / (GOAL_RATE * 100),
                monthly=m, fv10=fv(10), fv20=fv(20), fv30=fv(30), months=months)

### 5. 리밸런싱: 분류별 현재 비중 vs 목표 비중
def rebalance(H, first_day, today):
    tot = H["평가금액"].sum(); cur = H.groupby("분류")["평가금액"].sum()
    rows = []
    for c in [c for c in CATS if c in TARGET or c in cur.index]:
        w, t = cur.get(c, 0) / tot * 100, TARGET.get(c, 0)
        rows.append(dict(분류=c, 현재=w, 목표=t, 차이=w - t, 조정=(t - w) / 100 * tot, 필요=abs(w - t) > REBAL_BAND))
    nxt = pd.Timestamp(first_day)
    while nxt <= pd.Timestamp(today): nxt += pd.DateOffset(months=REBAL_MONTHS)
    return pd.DataFrame(rows), nxt

### 6. 손절 라인: 개별 종목은 같은 기간 지수 대비 성과로 판단 (지수 ETF는 손절 없음)
def stop_monitor(T, H, M):
    rows = []
    for h in H.to_dict("records"):
        bn = STOCK_BENCH.get(h["분류"])
        if not bn or bn not in M["bench"]:
            rows.append(dict(종목이름=h["종목이름"], 분류=h["분류"], 수익률=h["수익률"], 지수=None, 초과=None, 상태="🔵 지수형 · 장기보유")); continue
        t = T[T.티커 == h["티커"]]
        mine = curve(t, M["px"], M["idx"])[0]["손익률"].iloc[-1]
        ref  = bench_curve(t, M["bench"][bn], M["idx"]).iloc[-1]
        ex   = mine - ref
        st   = "🔴 손절 검토" if ex <= STOP_CUT else "🟡 주의·주목" if ex <= STOP_WARN else "🟢 정상"
        rows.append(dict(종목이름=h["종목이름"], 분류=h["분류"], 수익률=mine, 지수=ref, 지수명=bn, 초과=ex, 상태=st))
    return pd.DataFrame(rows)

### 7. 환율 효과: 해외 노출 자산의 수익 = 가격 효과 + 환율 효과
def fx_effect(T, H, fx):
    held = H[H["분류"].isin(FX_EXP)]
    if held.empty: return None
    b = T[(T.부호 > 0) & T.티커.isin(held.티커)]
    rate = fx.reindex(b["날짜"], method="ffill").bfill().values
    avg = b["금액"].sum() / (b["금액"] / rate).sum()                # 달러 환전 평균 환율 (가중 조화평균)
    cur = fx.iloc[-1]; val = held["평가금액"].sum(); pnl = held["수익"].sum()
    eff = val * (1 - avg / cur)
    return dict(평균환율=avg, 현재환율=cur, 환율변화=(cur / avg - 1) * 100, 평가=val, 수익=pnl, 환율효과=eff, 가격효과=pnl - eff,
                매입=held["매입금액"].sum())

### 8. 위험 분석: 현금흐름을 뺀 시간가중수익률(TWR)로 '기준가'를 만들어 펀드처럼 평가
def daily_ret(C):                                               # r_t = (평가_t − 그날 순입금) ÷ 평가_(t−1) − 1
    V, cf = C["평가"], C["순투자"].diff().fillna(C["순투자"])
    prev = V.shift(1)
    return ((V - cf) / prev - 1)[prev > 0].dropna()

def risk_stats(r, ref=None):
    if len(r) < 5: return None
    nav = (1 + r).cumprod(); dd = nav / nav.cummax() - 1
    ann = nav.iloc[-1] ** (252 / len(r)) - 1; vol = r.std() * np.sqrt(252)
    out = dict(TWR=(nav.iloc[-1] - 1) * 100, 연환산=ann * 100, 변동성=vol * 100, MDD=dd.min() * 100,
               샤프=(ann - RF) / vol if vol else np.nan, 베타=np.nan, nav=nav * 1000, dd=dd * 100)
    if ref is not None:
        x = pd.concat([r, ref], axis=1, join="inner").dropna()
        if len(x) > 5 and x.iloc[:, 1].var() > 0: out["베타"] = x.cov().iloc[0, 1] / x.iloc[:, 1].var()
    return out

def risk(C, M):
    t0 = C["손익률"].first_valid_index(); r = daily_ret(C)
    bret = {n: M["bench"][n][t0:].pct_change().dropna() for n in M["bench"]}
    ref = bret.get("코스피200")
    out = {"내 포트폴리오": risk_stats(r, ref)} | {n: risk_stats(b, ref) for n, b in bret.items()}
    held = [c for c in M["px"].columns if c in M["held"]]
    corr = M["px"][held][t0:].pct_change().dropna().corr() if len(held) > 1 else None
    return {k: v for k, v in out.items() if v}, corr

### 9. 몬테카를로: 과거 월수익률을 무작위 복원추출(부트스트랩) → 매달 적립하며 N년 뒤 자산 분포
def montecarlo(mret, w, v0, monthly, years=30, n=MC_PATHS, seed=42):
    r = (mret[list(w)] * pd.Series(w)).sum(axis=1).values             # 내 비중으로 섞은 과거 월수익률
    rng = np.random.default_rng(seed); V = np.full(n, float(v0)); pct = []
    for t in range(12 * years):
        V = (V + monthly) * (1 + r[rng.integers(0, len(r), n)])
        pct.append(np.percentile(V, [10, 25, 50, 75, 90]))
    pct = pd.DataFrame(pct, columns=["p10", "p25", "p50", "p75", "p90"], index=np.arange(1, 12 * years + 1) / 12)
    rm = (1 + GOAL_RATE) ** (1 / 12) - 1; t = pct.index.values * 12
    goal = v0 * (1 + rm) ** t + monthly * ((1 + rm) ** t - 1) / rm      # 연 10%로 꾸준히 갔을 때
    principal = v0 + monthly * t
    return dict(pct=pct, goal=pd.Series(goal, pct.index), principal=pd.Series(principal, pct.index),
                p_goal=(V >= goal[-1]).mean() * 100, p_loss=(V < principal[-1]).mean() * 100,
                hist=dict(mean=r.mean() * 12 * 100, vol=r.std() * np.sqrt(12) * 100, months=len(r)))
