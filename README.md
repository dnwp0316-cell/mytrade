# Final Project (26-2, AI 코딩을 통한 금융세상 읽기)
# 📈 My Trading Log — 적립식 장기투자 대시보드

노션 **My Trading Log** 페이지를 GitHub Actions가 **매시 30분** 자동 갱신하는 개인 투자 대시보드입니다.
(AI코딩을통한금융세상읽기 · 14주차 대시보드 만들기 → 기말 개인 프로젝트)

## Ground rules
- 매매일기·매매일지 DB는 **읽기만** → 보유주식 재계산 + FinanceDataReader 현재가 반영 → 요약·표·차트·분석 갱신
- 차트 PNG는 공개 저장소 **mychart**에 같은 경로로 덮어쓰고, 노션 이미지는 링크 끝 `?t=실행시각`만 바꿔 갱신
- 시간은 모두 한국 표준시(KST) · 토큰은 코드에 없음 (GitHub Secrets)

## Page construction

| 섹션 | 내용 | 기술 |
|---|---|---|
| 맨 위 두 줄 | 작성일자 / 총평가금액·총수익·총수익률 | 매시 갱신 |
| 📝 매매일기 | 최근 일기 1개 + 연결된 매매일지 표 → **매매일기 more**에 최신순 전체 | DB 관계형(relation) |
| 📦 보유주식 | 종목이름·티커·평가금액·수익·수익률·보유수량·매입가·평가단가·분류 + 합계 | 가중평균 매입가, 해외는 환율 환산 |
| 🥧 분류별 비율 | 파이차트 + 표 한 장 (목표 비중 비교) | matplotlib → mychart |
| 📈 수익률 분석 | **같은 날 같은 금액을 코스피200·S&P500·나스닥100에 넣었다면?** 비교, 분류별 평가금액 구성, 종목별 수익률, 환율과 매수 시점 | 현금흐름 일치 벤치마크 |
| 🎯 목표와 72의 법칙 | XIRR(연환산 수익률), 2배 걸리는 기간, 10·20·30년 복리 예상 | XIRR(이분법) |
| ⚖️ 리밸런싱 체크 | 분류별 현재·목표 비중, 조정 금액, 다음 정기 점검일(6개월) | 규칙 기반 |
| 🚦 손절 라인 모니터 | 개별 종목은 지수 대비 -5%p 주의 / -10%p 손절 검토, 지수 ETF는 장기보유 | 종목별 벤치마크 |
| 🌏 환율 효과 분석 | 해외 노출 자산 수익 = 가격(지수) 효과 + 환율 효과 | 평균 매수환율(가중 조화평균) |
| 🤖 자동 진단 리포트 | 숫자를 투자 원칙으로 해석한 한 줄 요약 7개 | 규칙 기반 자동 작성 |
| 📰 보유종목 뉴스 | 종목(지수)별 최근 7일 뉴스 2건 | Google 뉴스 RSS |
| 🗃️ 데이터베이스 | 매매일기 · 매매일지 · 보유주식 (맨 아래) | 보유주식은 없으면 자동 생성 |

커버 이미지도 매시간 총수익률·손익률 흐름으로 다시 그립니다.

## File formatting

```
mytrade/
├─ .github/workflows/
│  ├─ update.yml        # Hourly sync (trades + prices) : 매시 30분 + 수동 실행
│  └─ setup.yml         # Setup (first run only) : 페이지 구조·DB·예시 기록 만들기 (최초 1회)
├─ data/
│  ├─ trades.csv        # 매매 계획 (단가 빈칸 → 그날 실제 종가로 채움)
│  └─ diary.md          # 매매일기 원본 ({수익률} 등은 그날 실제 값으로 채움)
├─ src/
│  ├─ config.py         # 설정: 이름·목표 비중·벤치마크·섹션 제목·색
│  ├─ notion.py         # 노션 API 도우미 (블록 만들기 · 섹션 동기화)
│  ├─ market.py         # 시세·환율 조회 (FinanceDataReader)
│  ├─ portfolio.py      # 보유주식·손익률·벤치마크·XIRR·리밸런싱·손절·환율 효과 계산
│  ├─ charts.py         # 차트 4종 (분류별 비율, 수익률 분석, 종목·환율, 커버)
│  ├─ github_chart.py   # 차트를 mychart 저장소에 덮어쓰기
│  ├─ plan.py           # data/ 읽기
│  ├─ init_notion.py    # 최초 1회 초기화
│  └─ update.py         # 매시 갱신 (메인)
└─ requirements.txt     # finance-datareader 등
```

## Initial setting options (if needed,,)

1. **노션 통합 만들기**: https://www.notion.so/my-integrations → 새 통합 → *Internal Integration Secret* 복사
2. **노션 페이지 연결**: `My Trading Log` 페이지(빈 페이지) → 오른쪽 위 `•••` → **연결(Connections)** → 방금 만든 통합 추가
3. **GitHub 저장소 2개**
   - `mytrade` (Private): 이 폴더 전체 업로드 (`.github` 숨김 폴더 포함)
   - `mychart` (Public): **Add a README file 체크**해서 생성 (차트 이미지만 올라감)
4. **차트 토큰**: GitHub → Settings → Developer settings → Fine-grained tokens → Repository access: **mychart만** → Contents: **Read and write**
5. **Secrets 등록** (`mytrade` → Settings → Secrets and variables → Actions)
   - `NOTION_TOKEN` = 노션 통합 토큰
   - `GH_CHART_TOKEN` = 4번 토큰
6. **Actions → Setup (first run only) → Run workflow** (약 3~5분) → 노션에 전체 구조 + 예시 기록 + 첫 갱신
7. 이후에는 **Hourly sync**가 매시 30분 자동 실행 (바로 반영하려면 Actions에서 수동 실행)

> 저장소 이름을 `mychart`가 아닌 다른 이름으로 만들었다면 `mytrade` → Settings → Variables에 `CHART_REPO` = `내아이디/저장소이름` 추가

## How to update records

노션의 **매매일지** DB에 행을 추가하면 다음 실행 때 자동 반영됩니다.
- 날짜 · 종목이름 · 티커(국내 6자리, 미국은 영문 티커) · 매수/매도 · 수량 · 단가(원, 해외는 원화 환산 단가) · 분류 · 사유
- **매매일기** DB에 일기를 쓰고, 매매일지의 `매매일기` 칸에서 그 일기를 연결하면 일기 아래 표로 묶여 보입니다.

## Pilot test (Colab)

```python
!git clone https://github.com/<아이디>/mytrade.git   # private이면 토큰 필요 → 또는 파일 업로드
%cd mytrade
!pip -q install finance-datareader
!apt -qq install fonts-nanum > /dev/null && rm -rf ~/.cache/matplotlib   # 한글 글꼴 + 글꼴 캐시 초기화
!python src/update.py       # NOTION_TOKEN 없이 실행 → data/ 예시로 계산만, 차트는 out/ 폴더에 저장
```
