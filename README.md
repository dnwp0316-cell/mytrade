# Final Project (26-2, AI 코딩을 통한 금융세상 읽기)
# 📈 My Trading Log


- 매매일기·매매일지 DB는 **읽기만** → 보유주식 재계산 + FinanceDataReader 현재가 반영 → 요약·표·차트·분석 갱신
- 차트 PNG는 공개 저장소 **mychart**에 같은 경로로 덮어쓰고, 노션 이미지는 링크 끝 `?t=실행시각`만 바꿔 갱신
- 시간은 모두 한국 표준시(KST) · 토큰은 코드에 없음 (GitHub Secrets)

## Pages construction

**14주차 실습 (기준선)**

| 섹션 | 내용 | 사용 기술 |
|---|---|---|
| 맨 위 두 줄 | 작성일자 / 총평가금액·총수익·총수익률 | 매시 30분 자동 갱신 (GitHub Actions cron) |
| 📝 매매일기 | 최근 일기 + 연결된 매매일지 표 → **매매일기 more**에 최신순 전체 | Notion DB 관계형(relation) 조인 |
| 📦 보유주식 | 종목이름·티커·평가금액·수익·수익률·보유수량·매입가·평가단가·분류 + 합계 | 수량 가중평균 매입가, FinanceDataReader 실시간 시세, 달러 자산 원화 환산 |
| 🥧 분류별 비율 | 파이차트 + 표 한 장 (현재 vs 목표 비중) | matplotlib 렌더링 → GitHub REST API로 공개 저장소에 자동 커밋 → 캐시 무효화 링크(`?t=`) |

**추가 블록 5개** (블록마다 💡 Roles + 📐 계산 방법 토글)

| 블록 | 내용 | 사용 기술 |
|---|---|---|
| ① 📈 성과 점검 — 지수 대비 · 환율 효과 | 같은 날·같은 금액으로 코스피200·S&P500·나스닥100을 샀을 때와 비교 / 분류별 평가금액 / 종목별 수익률 / 환율과 매수 시점 / 해외 노출 자산 수익 = 가격(지수) 효과 + 환율 효과 | **현금흐름 일치 벤치마크** (가상 지수 투자 시뮬레이션), 달러 환전 평균환율(가중 조화평균)로 수익 분해 |
| ② 🛡️ 위험 분석 — 펀드식 기준가 | 펀드식 기준가, 최대낙폭(MDD), 변동성, 샤프지수, 베타, 상관관계 히트맵 | **시간가중수익률(TWR)** 로 입출금 효과 제거, 공분산 기반 베타 |
| ③ ⚖️ 투자 원칙 자동 점검 — 리밸런싱 · 손절 | 분류별 현재·목표 비중, 조정 금액, 다음 정기 점검일 / 개별 종목: 지수 대비 -5%p 주의 · -10%p 손절 검토, 지수 ETF: 장기보유 | 목표 비중 ±5%p 밴드 규칙, 종목별 현금흐름 일치 벤치마크 대비 초과수익 |
| ④ 🎯 목표 시뮬레이션 — 72의 법칙 · 몬테카를로 | 연환산 수익률, 2배 걸리는 기간, 30년 자산 분포(비관·보통·낙관), 목표 달성 확률, 원금 손실 확률 | **XIRR** (불규칙 현금흐름 내부수익률, 이분법 수치해석), **부트스트랩 몬테카를로** (2010년~ 실제 월수익률 1만 회 복원추출) |
| ⑤ 🧠 AI 투자 리포트 · 관련 뉴스 | 지표를 해석한 코멘트 + 근거 지표 7개 + 보유종목 최근 7일 뉴스(토글) | **Gemini API** (계산된 지표 JSON만 근거로 작성) + 실패 시 규칙 엔진으로 자동 대체, Google 뉴스 RSS 파싱 (XML) |
| 🗃️ 데이터베이스 | 매매일기 · 매매일지 · 보유주식 (맨 아래) | 보유주식 DB 자동 생성 → 열 검증·보충 → 행 upsert / 전량 매도 시 아카이브 |

커버 이미지도 매시간 총수익률·손익률 흐름으로 다시 그림.

## Used techniques 

- **자동화**: GitHub Actions `cron: 30 * * * *` + 수동 실행, `concurrency`로 겹쳐 실행 방지, Secrets로 토큰 관리
- **멱등(idempotent) 노션 동기화**: 섹션 제목을 기준점으로 현재 블록 구조와 목표 구조를 비교 → 같으면 **바뀐 칸만 PATCH**, 다르면 그 섹션만 재구성. 표·이미지 블록은 지우지 않고 행·링크만 갱신하며, 초기화를 여러 번 실행해도 중복이 생기지 않음
- **읽기 전용 원칙**: 매매일기·매매일지 DB에는 쓰지 않고, 매 실행마다 전체 매매기록을 다시 읽어 상태를 재계산 (이벤트 누락에 강함)
- **장애 대응**: API 429·5xx 재시도(백오프), 시세 조회 실패 시 추종 ETF → 매매 단가 순으로 대체, AI 실패 시 규칙 엔진
- **데이터 정합성**: 예시 매매의 단가는 매매일의 실제 종가로 채우고, 매매일기 속 수익률·환율도 그날의 실제 계산값으로 자동 기입
- **시각화**: 분류 색 고정 순서, 상승=빨강/하락=파랑(국내 관례), 선 끝 직접 이름표, 이중 축 미사용

## Files formatting

```
mytrade/
├─ .github/workflows/
│  ├─ update.yml        # Hourly sync (trades + prices) : 매시 30분 + 수동 실행
│  └─ setup.yml         # Setup (first run only) : 페이지 구조·DB·예시 기록 만들기 (최초 1회)
├─ data/
│  ├─ trades.csv        # 매매 계획 (단가 빈칸 → 그날 실제 종가로 채움)
│  └─ diary.md          # 매매일기 원본 ({수익률} 등은 그날 실제 값으로 채움)
├─ src/
│  ├─ config.py         # 설정: 목표 비중·벤치마크·섹션 제목·블록 설명·색
│  ├─ notion.py         # 노션 API 도우미 (블록 만들기 · 섹션 동기화 · 토글)
│  ├─ market.py         # 시세·환율 조회 (FinanceDataReader)
│  ├─ portfolio.py      # 보유주식·손익률·벤치마크·XIRR·TWR·위험지표·몬테카를로·리밸런싱·손절·환율 효과
│  ├─ charts.py         # 차트 6종 (분류별 비율, 수익률, 종목·환율, 위험, 몬테카를로, 커버)
│  ├─ ai.py             # Gemini AI 리포트 (선택)
│  ├─ github_chart.py   # 차트를 mychart 저장소에 덮어쓰기
│  ├─ plan.py           # data/ 읽기
│  ├─ init_notion.py    # 최초 1회 초기화
│  └─ update.py         # 매시 갱신 (메인)
└─ requirements.txt     # finance-datareader 등
```

## Initial setting 

1. **노션 연결 만들기**: 노션 설정 → 개발자 도구 → **개발자 연결** → `+ 신규 연결` (인증 유형: API 토큰) → API 토큰 복사
2. **노션 페이지 연결**: `My Trading Log` 페이지(빈 페이지) → 오른쪽 위 `•••` → **연결(Connections)** → 방금 만든 연결 추가
3. **GitHub 저장소 2개**
   - `mytrade` (Private): 이 폴더 전체 업로드 (`.github` 숨김 폴더 포함)
   - `mychart` (Public): **Add a README file 체크**해서 생성 (차트 이미지만 올라감)
4. **차트 토큰**: GitHub → Settings → Developer settings → Fine-grained tokens → Repository access: **mychart만** → Contents: **Read and write**
5. **Secrets 등록** (`mytrade` → Settings → Secrets and variables → Actions)
   - `NOTION_TOKEN` = 노션 API 토큰
   - `GH_CHART_TOKEN` = 4번 토큰
   - `GEMINI_API_KEY` = (선택) https://aistudio.google.com/apikey 에서 무료 발급 → AI 리포트 활성화
6. **Actions → Setup (first run only) → Run workflow** (약 3~5분) → 노션에 전체 구조 + 예시 기록 + 첫 갱신
7. 이후에는 **Hourly sync**가 매시 30분 자동 실행 (바로 반영하려면 Actions에서 수동 실행)

> 저장소 이름을 `mychart`가 아닌 다른 이름으로 만들었다면 `mytrade` → Settings → Variables에 `CHART_REPO` = `내아이디/저장소이름` 추가

## How to add records

노션의 **매매일지** DB에 행을 추가하면 다음 실행 때 자동 반영됨.
- 날짜 · 종목이름 · 티커(국내 6자리, 미국은 영문 티커) · 매수/매도 · 수량 · 단가(원, 해외는 원화 환산 단가) · 분류 · 사유
- 단가를 비워 두면 그날 실제 종가(해외는 원화 환산)로 자동 계산함 (표에 `*` 표시)
- **매매일기** DB에 일기를 쓰고, 매매일지의 `매매일기` 칸에서 그 일기를 연결하면 일기 아래 표로 묶여 표시됨.

## Pilot test in Colab

```python
!git clone https://github.com/<아이디>/mytrade.git   # private이면 토큰 필요 → 또는 파일 업로드
%cd mytrade
!pip -q install finance-datareader
!apt -qq install fonts-nanum > /dev/null && rm -rf ~/.cache/matplotlib   # 한글 글꼴 + 글꼴 캐시 초기화
!python src/update.py       # NOTION_TOKEN 없이 실행 → data/ 예시로 계산만, 차트는 out/ 폴더에 저장
```
