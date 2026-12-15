#########################
### 설정 (여기만 고치면 됨) ###
#########################

import os
from datetime import datetime, timedelta, timezone

### 1. 기본 정보
PAGE_TITLE = "My Trading Log"                              # 노션 페이지 제목 (이 이름으로 찾음)
KST        = timezone(timedelta(hours=9))                   # 한국 표준시
now_kst    = lambda: datetime.now(KST)

### 2. 분류 · 목표 비중 · 투자 원칙
CATS   = ["국내종목", "국내ETF", "해외종목", "국내ETF-해외", "해외ETF"]   # 분류 (순서 = 차트 색 순서)
USD    = {"해외종목", "해외ETF"}                                         # 달러로 거래되는 분류
FX_EXP = {"해외종목", "해외ETF", "국내ETF-해외"}                         # 환율에 노출된 분류 (환헤지 X)
TARGET = {"국내종목": 25, "국내ETF": 20, "국내ETF-해외": 45, "해외ETF": 10}  # 목표 비중 (%)
REBAL_BAND   = 5          # 목표 대비 ±5%p 벗어나면 리밸런싱
REBAL_MONTHS = 6          # 6개월마다 리밸런싱 점검
GOAL_RATE    = 0.10       # 목표 수익률 (연복리 10%)
STOP_WARN, STOP_CUT = -5, -10                                          # 지수 대비 -5%p 주의, -10%p 손절 검토
RF        = 0.025          # 무위험수익률 가정 (연, 샤프지수 계산용)
MC_START  = "2010-01-01"   # 몬테카를로: 이 날짜 이후 실제 월수익률로 시뮬레이션
MC_PATHS  = 10000          # 시뮬레이션 횟수
AI_MODELS = ["gemini-flash-latest", "gemini-2.5-flash"]               # GEMINI_API_KEY 있을 때 앞에서부터 시도

### 3. 벤치마크 (FinanceDataReader 심볼, 앞에서부터 시도)
BENCH   = {"코스피200": ["KS200", "102110"], "S&P500": ["US500", "SPY"], "나스닥100": ["^NDX", "QQQ"]}  # 실패 시 추종 ETF로 대체
BENCH_KRW = {"코스피200": False, "S&P500": True, "나스닥100": True}    # True면 원화로 환산해 비교
STOCK_BENCH = {"국내종목": "코스피200", "해외종목": "S&P500"}          # 개별종목 손절 비교 기준 지수

SHORT = {"102110": "코스피200 ETF", "360750": "S&P500 ETF", "367380": "나스닥100 ETF", "SCHD": "SCHD"}   # 차트용 짧은 이름

### 4. 노션 섹션 제목 (페이지에서 이 제목으로 위치를 찾음 → 바꾸면 안 됨)
SEC = dict(diary="📝 매매일기", hold="📦 보유주식", alloc="🥧 분류별 비율",                 # ← 14주차 실습 (기준선)
           b1="① 📈 성과 점검 — 지수 대비 · 환율 효과",                                  # ← 추가 블록 5개
           b2="② 🛡️ 위험 분석 — 펀드식 기준가",
           b3="③ ⚖️ 투자 원칙 자동 점검 — 리밸런싱 · 손절",
           b4="④ 🎯 목표 시뮬레이션 — 72의 법칙 · 몬테카를로",
           b5="⑤ 🧠 AI 투자 리포트 · 관련 뉴스", db="🗃️ 데이터베이스")
ORDER = ["diary", "hold", "alloc", "b1", "b2", "b3", "b4", "b5"]                          # 페이지 순서
ROLES = dict(                                                                             # 블록마다 Roles (역할)
    b1="같은 날·같은 금액으로 지수를 샀을 때와 성과 비교 · 미국 ETF 손익에서 환율 몫 분리",
    b2="입출금 효과를 뺀 기준가로 흔들림(변동성·최대낙폭)과 지수와의 동조성(베타·상관관계) 측정",
    b3="14주차 투자 원칙(6개월 리밸런싱, 개별종목 지수 대비 -5%p 주의 · -10%p 손절)을 매시간 규칙으로 자동 점검",
    b4="목표 연 10%(72의 법칙 → 7.2년마다 2배)의 현실성 확인 · 지금 속도로 적립 시 30년 뒤 결과 범위를 확률로 제시",
    b5="계산된 지표만 근거로 AI가 현재 상태와 다음 할 일을 매시간 한 단락으로 정리 · 보유종목 뉴스는 토글로 모음")

MORE_TITLE = "매매일기 more"                                    # 하위 페이지 (아이콘 📚)
DB = dict(diary="매매일기", trade="매매일지", hold="보유주식")

### 5. 차트 저장소 (mychart, public)
CHART_REPO   = os.getenv("CHART_REPO") or f"{os.getenv('GITHUB_REPOSITORY_OWNER', 'me')}/mychart"
CHART_BRANCH = os.getenv("CHART_BRANCH", "main")
OUT_DIR      = os.path.join(os.path.dirname(__file__), "..", "out")       # 로컬 미리보기 저장 위치

### 6. 차트 색 (분류는 고정 순서, 상승=빨강 / 하락=파랑 한국식)
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
CAT_COLOR = dict(zip(CATS, PALETTE))
UP, DOWN, INK, INK2, GRID = "#ec4647", "#257de0", "#191919", "#666666", "#e5e5e5"
