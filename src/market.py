#########################
### 시세 · 환율 조회 (FinanceDataReader) ###
#########################

import pandas as pd
import FinanceDataReader as fdr
from config import USD, BENCH, BENCH_KRW, now_kst

def history(symbol, start):                                   # 종가 시계열 (실패하면 빈 Series)
    try:
        s = fdr.DataReader(symbol, start)["Close"].dropna().astype(float)
        s.index = pd.to_datetime(s.index)
        if s.index.tz is not None: s.index = s.index.tz_localize(None)
        s.index = s.index.normalize()
        return s[~s.index.duplicated(keep="last")]
    except Exception as e:
        print(f"⚠️ {symbol} 시세 조회 실패: {e}"); return pd.Series(dtype=float)

def first_ok(symbols, start):                                  # 여러 심볼 중 먼저 성공하는 것
    for s in symbols:
        x = history(s, start)
        if len(x): return x
    return pd.Series(dtype=float)

align = lambda s, idx: s.reindex(s.index.union(idx)).ffill().bfill().reindex(idx)   # 휴장일은 직전 종가

def load(T, start):
    """매매일지 T의 종목·환율·벤치마크 → 영업일 기준 가격표 (해외 종목은 원화 환산)"""
    idx  = pd.bdate_range(start, now_kst().date())
    fx   = align(history("USD/KRW", start), idx)
    if fx.isna().all(): fx[:] = 1400.0; print("⚠️ 환율 조회 실패 → 1,400원 가정")
    px, usd, fails = {}, {}, []
    for tk, cat in T.groupby("티커")["분류"].first().items():
        s = history(tk, start)
        if s.empty:                                            # 조회 실패 → 마지막 매매 단가로 대체
            fails.append(tk); px[tk] = pd.Series(T[T.티커 == tk]["단가"].iloc[-1], index=idx); continue
        s = align(s, idx)
        if cat in USD: usd[tk] = s; px[tk] = s * fx            # 달러 가격 × 환율 = 원화 가격
        else:          px[tk] = s
    bench = {}
    for name, syms in BENCH.items():
        s = first_ok(syms, start)
        if len(s): bench[name] = align(s, idx) * (fx if BENCH_KRW[name] else 1)
    return dict(idx=idx, fx=fx, px=pd.DataFrame(px), usd=pd.DataFrame(usd), bench=pd.DataFrame(bench), fails=fails)

def monthly_returns(start):
    """몬테카를로용: 지수의 과거 월수익률 (해외는 원화 환산)"""
    fx = history("USD/KRW", start)
    out = {}
    for name, syms in BENCH.items():
        s = first_ok(syms, start)
        if s.empty: continue
        if BENCH_KRW[name]: s = (s * fx.reindex(s.index, method="ffill")).dropna()
        out[name] = s.resample("ME").last().pct_change()
    return pd.DataFrame(out).dropna()
