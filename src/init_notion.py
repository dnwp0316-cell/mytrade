#########################
### 최초 1회: My Trading Log 페이지 구조 + 매매일기·매매일지 DB 만들기 ###
#########################
# 노션에 빈 페이지 "My Trading Log"를 만들고 통합(Integration)을 연결한 뒤 GitHub Actions에서 Setup 실행.
# 이미 있는 구조·DB·기록은 건드리지 않으므로 여러 번 실행해도 안전하다. 마지막에 update.main()으로 첫 갱신까지 한다.

from config import *
import notion as N, plan, update

WAIT = "첫 동기화를 기다리는 중…"

### 1. 페이지 뼈대 (위에서부터 순서대로 추가 → 노션에서도 이 순서로 보임)
def skeleton(page):
    kids = N.children(page)
    if any(b["type"] == "heading_2" and N.plain(b) == SEC["diary"] for b in kids):
        print("ℹ️ 페이지 구조가 이미 있음 → 건너뜀"); return
    if kids: print(f"ℹ️ 페이지에 원래 있던 블록 {len(kids)}개는 그대로 두고 아래에 추가")
    N.append(page, [N.para(N.rt("📅 작성일자  ", True), WAIT), N.para(N.rt("💰 총평가금액 · 총수익 · 총수익률  ", True), WAIT),
                    N.divider(), N.h2(SEC["diary"]), N.para(WAIT)])
    N.req("POST", "/pages", {"parent": {"page_id": page}, "icon": {"type": "emoji", "emoji": "📚"},
                             "properties": {"title": {"title": [N.rt(MORE_TITLE)]}}})        # 매매일기 more (하위 페이지)
    rest = []
    for k in ["hold", "alloc", "perf", "goal", "rebal", "stop", "fx", "report", "news"]: rest += [N.h2(SEC[k]), N.para(WAIT)]
    N.append(page, rest + [N.h2(SEC["db"])])
    N.req("PATCH", f"/pages/{page}", {"icon": {"type": "emoji", "emoji": "📈"}})
    print("🆕 페이지 구조 생성")

### 2. 매매일기 · 매매일지 데이터베이스 (페이지 맨 아래)
def databases(page):
    dbs = N.child_dbs(page)
    if DB["diary"] not in dbs:
        dbs[DB["diary"]] = N.req("POST", "/databases", {"parent": {"type": "page_id", "page_id": page}, "is_inline": True,
            "title": [N.rt(DB["diary"])], "icon": {"type": "emoji", "emoji": "📝"},
            "properties": {"제목": {"title": {}}, "날짜": {"date": {}}, "내용": {"rich_text": {}}}})["id"]; print("🆕 매매일기 DB")
    if DB["trade"] not in dbs:
        dbs[DB["trade"]] = N.req("POST", "/databases", {"parent": {"type": "page_id", "page_id": page}, "is_inline": True,
            "title": [N.rt(DB["trade"])], "icon": {"type": "emoji", "emoji": "🧾"},
            "properties": {"종목이름": {"title": {}}, "날짜": {"date": {}}, "티커": {"rich_text": {}},
                           "매수/매도": {"select": {"options": [{"name": "매수", "color": "red"}, {"name": "매도", "color": "blue"}]}},
                           "수량": {"number": {"format": "number"}}, "단가": {"number": {"format": "won"}},
                           "분류": {"select": {"options": [{"name": c} for c in CATS]}}, "사유": {"rich_text": {}},
                           DB["diary"]: {"relation": {"database_id": dbs[DB["diary"]], "single_property": {}}}}})["id"]; print("🆕 매매일지 DB")
    return dbs

### 3. 예시 기록 넣기 (DB가 비어 있을 때만): 단가는 매매일의 실제 종가
def seed(dbs):
    if N.query(dbs[DB["trade"]]): print("ℹ️ 매매일지에 기록이 이미 있음 → 예시 입력 건너뜀"); return
    rows, M = plan.trades(); D = plan.diaries(rows, M)
    ids = {}
    for d in D:
        ids[d["날짜"]] = N.req("POST", "/pages", {"parent": {"database_id": dbs[DB["diary"]]}, "properties": {
            "제목": {"title": [N.rt(d["제목"])]}, "날짜": {"date": {"start": d["날짜"]}}, "내용": {"rich_text": [N.rt(d["내용"][:2000])]}},
            "children": [N.para(d["내용"][:2000])]})["id"]
    days = sorted(ids)
    for r in rows:                                                 # 매매일 이후 가장 가까운 일기에 연결
        day = f"{r['날짜']:%Y-%m-%d}"; link = next((ids[x] for x in days if x >= day), None)
        N.req("POST", "/pages", {"parent": {"database_id": dbs[DB["trade"]]}, "properties": {
            "종목이름": {"title": [N.rt(r["종목이름"])]}, "날짜": {"date": {"start": day}}, "티커": {"rich_text": [N.rt(r["티커"])]},
            "매수/매도": {"select": {"name": r["매수/매도"]}}, "수량": {"number": r["수량"]}, "단가": {"number": r["단가"]},
            "분류": {"select": {"name": r["분류"]}}, "사유": {"rich_text": [N.rt(r["사유"])]},
            **({DB["diary"]: {"relation": [{"id": link}]}} if link else {})}})
    print(f"🆕 매매일기 {len(D)}개 · 매매일지 {len(rows)}건 입력")

if __name__ == "__main__":
    page = N.find_page(PAGE_TITLE)
    skeleton(page); seed(databases(page))
    update.main()                                                  # 보유주식 DB 생성 + 첫 갱신
