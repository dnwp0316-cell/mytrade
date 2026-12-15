#########################
### 차트 (PNG) ###
#########################

import io, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.font_manager as fm, matplotlib.ticker as mt
from config import *

### 1. 한글 글꼴 · 기본 스타일 (격자·축은 흐리게, 선은 2px)
names = {f.name for f in fm.fontManager.ttflist}
plt.rcParams["font.family"] = next((n for n in ["NanumGothic", "Malgun Gothic", "AppleGothic", "Noto Sans CJK KR",
                                                 "Noto Sans CJK JP"] if n in names), "DejaVu Sans")
plt.rcParams.update({"axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": GRID, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
                     "axes.axisbelow": True, "xtick.color": INK2, "ytick.color": INK2, "axes.labelcolor": INK2,
                     "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlecolor": INK, "axes.titlelocation": "left",
                     "legend.frameon": False, "figure.facecolor": "white", "lines.linewidth": 2})
won  = mt.FuncFormatter(lambda v, _: f"{v / 1e4:,.0f}만")
pct  = mt.FuncFormatter(lambda v, _: f"{v:+.0f}%")

def png(fig, name):                                             # PNG bytes 반환 + out/ 에 미리보기 저장
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=130, bbox_inches="tight"); plt.close(fig)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, name), "wb") as f: f.write(buf.getvalue())
    return buf.getvalue()

def end_label(ax, s, text, color, y=None):                      # 선 끝에 직접 이름표 (y: 겹침 피한 위치)
    ax.annotate(text, (s.index[-1], s.iloc[-1]), xytext=(s.index[-1] + pd.Timedelta(days=3), s.iloc[-1] if y is None else y),
                textcoords="data", va="center", fontsize=10, color=INK, fontweight="bold")
    ax.plot(s.index[-1], s.iloc[-1], "o", ms=6, color=color, mec="white", mew=1.5)

def spread(vals, gap):                                          # 끝값들을 최소 간격 gap 이상 벌린 y 위치
    order = np.argsort(vals); ys = np.array(vals, float)[order]
    for i in range(1, len(ys)): ys[i] = max(ys[i], ys[i - 1] + gap)
    ys -= (ys.mean() - np.mean(vals)) * (len(ys) > 1)              # 전체가 위로 밀리지 않게 가운데 정렬
    out = np.empty_like(ys); out[order] = ys; return out

### 2. 분류별 비율: 파이차트 + 표 (평가금액 0원 분류 제외)
def alloc(H, stamp):
    g = H.groupby("분류")["평가금액"].sum(); g = g[g > 0]; g = g.reindex([c for c in CATS if c in g.index])
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw=dict(width_ratios=[1, 1.2]))
    a.pie(g, colors=[CAT_COLOR[c] for c in g.index], startangle=90, counterclock=False,
          wedgeprops=dict(edgecolor="white", linewidth=2, width=0.62), autopct="%.1f%%", pctdistance=1.2,
          textprops=dict(color=INK, fontsize=11, fontweight="bold"))
    a.text(0, 0, f"총 {g.sum() / 1e4:,.0f}만원", ha="center", va="center", fontsize=13, fontweight="bold", color=INK)
    a.set_title("분류별 평가금액 비중", pad=14)
    rows = [["■", c, f"{v:,.0f}원", f"{v / g.sum() * 100:.1f}%", f"{TARGET.get(c, 0)}%"] for c, v in g.items()]
    tb = b.table(cellText=rows + [["", "합계", f"{g.sum():,.0f}원", "100.0%", f"{sum(TARGET.values())}%"]],
                 colLabels=["", "분류", "평가금액", "현재 비중", "목표 비중"], colWidths=[.06, .27, .3, .19, .19],
                 loc="center", cellLoc="center")
    tb.auto_set_font_size(False); tb.set_fontsize(11); tb.scale(1, 2.1); b.axis("off")
    for (r, c), cell in tb.get_celld().items():
        cell.set_edgecolor(GRID)
        if r == 0: cell.set_facecolor("#f4f4f4"); cell.get_text().set_fontweight("bold")
        if c == 0 and 0 < r <= len(rows): cell.get_text().set_color(CAT_COLOR[rows[r - 1][1]]); cell.get_text().set_fontsize(15)
        if r == len(rows) + 1: cell.get_text().set_fontweight("bold")
    fig.text(0.99, 0.01, f"기준 {stamp} KST", ha="right", fontsize=9, color=INK2)
    return png(fig, "allocation.png")

### 3. 수익률 분석: 내 포트폴리오 vs 지수 (같은 날 같은 금액 투자 가정) + 평가금액 구성
def performance(C, B, by_cat, stamp):
    s = C["손익률"].dropna(); t0 = s.index[0]
    fig, (a, b) = plt.subplots(2, 1, figsize=(11, 7.6), sharex=True, gridspec_kw=dict(height_ratios=[1.15, 1], hspace=0.28))
    a.axhline(0, color=INK2, lw=1)
    lines = [("내 포트폴리오", s, PALETTE[0], 3)] + [(n, B[n][t0:].dropna(), PALETTE[i + 1], 2) for i, n in enumerate(B)]
    for i, (n, x, col, w) in enumerate(lines):
        a.plot(x.index, x, color=col, lw=w, label=n, zorder=5 if i == 0 else 3)
    lo, hi = a.get_ylim(); ys = spread([x.iloc[-1] for _, x, _, _ in lines], (hi - lo) * 0.075)
    for (n, x, col, _), y in zip(lines, ys): end_label(a, x, f"{n} {x.iloc[-1] + 0.0:+.1f}%".replace("-0.0%", "0.0%"), col, y)
    a.yaxis.set_major_formatter(pct)                              # 선 끝에 이름이 있어 범례 생략
    a.set_title("누적 손익률 — 같은 날 같은 금액을 지수에 넣었다면?")
    cats = [c for c in CATS if c in by_cat.columns]
    v = by_cat.loc[t0:, cats]
    b.stackplot(v.index, v.T.values, colors=[CAT_COLOR[c] for c in cats], labels=cats, edgecolor="white", linewidth=1)
    b.plot(C.loc[t0:, "순투자"], color=INK, lw=2, ls="--", label="순투자금 (매수−매도)")
    end_label(b, C.loc[t0:, "평가"], f"평가 {C['평가'].iloc[-1] / 1e4:,.0f}만", INK)
    b.yaxis.set_major_formatter(won); b.legend(loc="upper left", ncol=3, fontsize=10)
    b.set_title("평가금액 구성 (분류별) vs 순투자금")
    for ax in (a, b): ax.margins(x=0.01); ax.set_xlim(t0, s.index[-1] + pd.Timedelta(days=(s.index[-1] - t0).days * 0.2))
    b.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%y.%m"))
    fig.text(0.99, 0.005, f"기준 {stamp} KST · 해외 지수는 원화 환산", ha="right", fontsize=9, color=INK2)
    return png(fig, "performance.png")

### 4. 종목별 수익률 (상승 빨강 / 하락 파랑) + 환율과 해외자산 매수 시점
def stocks(H, T, fx, fxe, stamp):
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw=dict(width_ratios=[1, 1.15], wspace=0.35))
    h = H.sort_values("수익률")
    a.barh(h["종목이름"], h["수익률"], color=[UP if v >= 0 else DOWN for v in h["수익률"]], height=0.6)
    a.axvline(0, color=INK2, lw=1); a.xaxis.set_major_formatter(pct); a.grid(axis="y", visible=False)
    for y, v in enumerate(h["수익률"]):
        a.text(v, y, f" {v:+.1f}% ", va="center", ha="left" if v >= 0 else "right", fontsize=10, color=INK, fontweight="bold")
    lim = max(abs(h["수익률"]).max() * 1.45, 5); a.set_xlim(-lim, lim)
    a.set_title("종목별 수익률")
    t0 = T["날짜"].min(); f = fx[t0 - pd.Timedelta(days=20):]
    b.plot(f.index, f, color=PALETTE[0], lw=2)
    buys = T[(T.부호 > 0) & T.분류.isin(FX_EXP)]
    if len(buys):
        b.scatter(buys["날짜"], fx.reindex(buys["날짜"], method="ffill"), s=70, color=PALETTE[1], edgecolor="white", lw=2,
                  zorder=5, label="해외자산 매수일")
    if fxe:
        b.axhline(fxe["평균환율"], color=INK2, ls="--", lw=1.2, label=f"평균 매수환율 {fxe['평균환율']:,.0f}원")
    end_label(b, f, f"{f.iloc[-1]:,.0f}원", PALETTE[0])
    b.set_xlim(f.index[0], f.index[-1] + pd.Timedelta(days=(f.index[-1] - f.index[0]).days * 0.16))
    b.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%y.%m")); b.legend(loc="best", fontsize=9)
    b.set_title("원/달러 환율과 해외자산 매수 시점")
    fig.text(0.99, 0.005, f"기준 {stamp} KST", ha="right", fontsize=9, color=INK2)
    return png(fig, "stocks.png")

### 5. 커버 이미지 (노션 상단 배너)
def cover(S, C, stamp):
    fig = plt.figure(figsize=(15, 4.2)); ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off")
    ax.imshow(np.linspace(0, 1, 256)[None, :], aspect="auto", extent=[0, 1, 0, 1],
              cmap=matplotlib.colors.LinearSegmentedColormap.from_list("bg", ["#0e3d7e", "#1b64be"]))
    s = C["손익률"].dropna()
    if len(s) > 1:                                              # 오른쪽 배경에 손익률 흐름
        x = np.linspace(0.52, 0.97, len(s)); y = 0.33 + (s - s.min()) / (s.max() - s.min() + 1e-9) * 0.3
        ax.plot(x, y, color="white", alpha=0.5, lw=3); ax.fill_between(x, 0.3, y, color="white", alpha=0.08)
    ax.text(0.04, 0.62, "My Trading Log", color="white", fontsize=40, fontweight="bold", va="center")
    ax.text(0.04, 0.44, f"{OWNER}의 적립식 장기투자 대시보드 · 분산 · 분할 · 장기", color="#cce3fd", fontsize=17, va="center")
    sign = "▲" if S["수익률"] >= 0 else "▼"
    ax.text(0.96, 0.74, f"{sign} {S['수익률']:+.2f}%  ·  {S['평가'] / 1e4:,.0f}만원", color="white", fontsize=18,
            fontweight="bold", ha="right", va="center")
    ax.text(0.96, 0.25, f"updated {stamp} KST", color="#9dc8f7", fontsize=11, ha="right")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    buf = io.BytesIO(); fig.savefig(buf, format="png", dpi=120); plt.close(fig)
    os.makedirs(OUT_DIR, exist_ok=True); open(os.path.join(OUT_DIR, "cover.png"), "wb").write(buf.getvalue())
    return buf.getvalue()

### 6. 위험 분석: 고점 대비 하락폭(언더워터) + 보유종목 상관관계 히트맵
def risk(RK, corr, names, stamp):
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw=dict(width_ratios=[1.25, 1], wspace=0.3))
    for i, (n, st) in enumerate(RK.items()):
        dd = st["dd"]; col = PALETTE[i]
        if i == 0: a.fill_between(dd.index, dd, 0, color=col, alpha=0.18, lw=0)
        a.plot(dd.index, dd, color=col, lw=3 if i == 0 else 1.6, label=f"{n} (MDD {st['MDD']:.1f}%)")
    a.axhline(0, color=INK2, lw=1); a.yaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    a.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%y.%m")); a.legend(loc="lower left", fontsize=9)
    a.set_title("고점 대비 하락폭 (기준가 기준)")
    if corr is not None:
        cmap = matplotlib.colors.LinearSegmentedColormap.from_list("div", [DOWN, "#efefef", UP])
        lab = [SHORT.get(t, names.get(t, t)[:8]) for t in corr.columns]
        b.imshow(corr.values, cmap=cmap, vmin=-1, vmax=1); b.grid(False)
        b.set_xticks(range(len(lab)), lab, rotation=40, ha="right", fontsize=9); b.set_yticks(range(len(lab)), lab, fontsize=9)
        for (i, j), v in np.ndenumerate(corr.values):
            b.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=9, color=INK)
        for sp in b.spines.values(): sp.set_visible(False)
        b.set_title("보유종목 일수익률 상관관계")
    else: b.axis("off")
    fig.text(0.99, -0.06, f"기준 {stamp} KST · 상관관계: 빨강=같이 움직임, 파랑=반대로 움직임 (분산 효과)", ha="right", fontsize=9, color=INK2)
    return png(fig, "risk.png")

### 7. 몬테카를로 팬 차트: 10~90% 범위, 25~75% 범위, 중앙값 vs 원금 · 연 10% 목표
def montecarlo(MC, stamp):
    p = MC["pct"]; eok = mt.FuncFormatter(lambda v, _: f"{v / 1e8:,.0f}억" if v >= 1e9 else f"{v / 1e8:,.1f}억")
    fig, a = plt.subplots(figsize=(11, 4.8))
    a.fill_between(p.index, p.p10, p.p90, color="#cce3fd", lw=0, label="10~90% 범위")
    a.fill_between(p.index, p.p25, p.p75, color="#84b9f3", lw=0, label="25~75% 범위")
    a.plot(p.index, p.p50, color="#1757ac", lw=3, label="중앙값")
    a.plot(MC["goal"].index, MC["goal"], color=PALETTE[1], lw=2, ls="--", label="연 10% 목표")
    a.plot(MC["principal"].index, MC["principal"], color=INK, lw=1.6, ls=":", label="넣은 원금")
    ys = spread([p.p50.iloc[-1], MC["goal"].iloc[-1], MC["principal"].iloc[-1]], (p.p90.max()) * 0.06)
    for (txt, v), y in zip([("중앙값", p.p50.iloc[-1]), ("목표", MC["goal"].iloc[-1]), ("원금", MC["principal"].iloc[-1])], ys):
        a.annotate(f"{txt} {v / 1e8:,.1f}억", (p.index[-1], v), xytext=(p.index[-1] + 0.4, y), textcoords="data",
                   va="center", fontsize=10, fontweight="bold", color=INK)
    a.set_xlim(0, p.index[-1] * 1.13); a.set_ylim(0, None); a.yaxis.set_major_formatter(eok)
    a.xaxis.set_major_formatter(mt.FuncFormatter(lambda v, _: f"{v:.0f}년")); a.legend(loc="upper left", fontsize=9)
    a.set_title(f"앞으로 30년, 매달 같은 금액을 계속 넣으면? (과거 월수익률 {MC['hist']['months']}개월로 {MC_PATHS:,}회 시뮬레이션)")
    fig.text(0.99, 0.005, f"기준 {stamp} KST · 과거 수익률이 미래를 보장하지 않음", ha="right", fontsize=9, color=INK2)
    return png(fig, "montecarlo.png")
