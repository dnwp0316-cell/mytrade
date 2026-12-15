#########################
### 노션 API 도우미 ###
#########################

import os, time, requests

API = "https://api.notion.com/v1"
VER = "2022-06-28"                                          # 안정적인 API 버전 고정

### 1. 요청 (429·5xx는 잠시 쉬고 재시도)
def req(method, path, body=None):
    h = {"Authorization": f"Bearer {os.environ['NOTION_TOKEN']}", "Notion-Version": VER,
         "Content-Type": "application/json"}
    for i in range(6):
        r = requests.request(method, API + path, headers=h, json=body, timeout=30)
        if r.status_code in (409, 429, 500, 502, 503, 504):
            time.sleep(1.5 * (i + 1)); continue
        if not r.ok: raise RuntimeError(f"Notion {method} {path} → {r.status_code}: {r.text[:400]}")
        return r.json()
    raise RuntimeError(f"Notion {method} {path} 재시도 초과")

def paged(method, path, body=None):                          # 페이지네이션 결과 모두 모으기
    out, cur = [], None
    while True:
        if method == "GET": r = req("GET", path + ("&" if "?" in path else "?") + "page_size=100" + (f"&start_cursor={cur}" if cur else ""))
        else:               r = req(method, path, {**(body or {}), "page_size": 100, **({"start_cursor": cur} if cur else {})})
        out += r["results"]
        if not r.get("has_more"): return out
        cur = r["next_cursor"]

### 2. 텍스트 · 블록 만들기
def rt(text, bold=False, color="default", link=None):        # rich text 한 조각
    t = {"type": "text", "text": {"content": str(text)[:2000]}, "annotations": {"bold": bold, "color": color}}
    if link: t["text"]["link"] = {"url": link}
    return t

def rts(x):                                                   # 문자열 / 조각 / 조각 리스트 → 리스트
    if x is None: return []
    if isinstance(x, str): return [rt(x)] if x else []
    if isinstance(x, dict): return [x]
    return [y for part in x for y in rts(part)]

def _blk(t, x, **kw): return {"type": t, t: {"rich_text": rts(x), **kw}}
para    = lambda *x: _blk("paragraph", list(x))
h2      = lambda x: _blk("heading_2", x)
h3      = lambda x: _blk("heading_3", x)
bullet  = lambda *x: _blk("bulleted_list_item", list(x))
quote   = lambda *x: _blk("quote", list(x))
callout = lambda emoji, *x: _blk("callout", list(x), icon={"type": "emoji", "emoji": emoji}, color="gray_background")
divider = lambda: {"type": "divider", "divider": {}}
toggle  = lambda title, kids: {"type": "toggle", "toggle": {"rich_text": rts(title), "children": kids}}   # 접기 블록 (자식 1단계만)
image   = lambda url: {"type": "image", "image": {"type": "external", "external": {"url": url}}}

def table(rows, header=True):                                  # rows: [[셀, ...], ...] 첫 행 = 머리글
    return {"type": "table", "table": {"table_width": len(rows[0]), "has_column_header": header,
            "has_row_header": False, "children": [trow(r) for r in rows]}}
trow = lambda cells: {"type": "table_row", "table_row": {"cells": [rts(c) for c in cells]}}

### 3. 읽기
def plain(b):                                                  # 블록의 글자만
    return "".join(t.get("plain_text", t.get("text", {}).get("content", "")) for t in b.get(b["type"], {}).get("rich_text", []))

def sig(rich):                                                 # 내용 비교용 서명 (글자·굵게·색·링크)
    return [(t.get("text", {}).get("content", t.get("plain_text", "")), t.get("annotations", {}).get("bold", False),
             t.get("annotations", {}).get("color", "default"), (t.get("text", {}).get("link") or {}).get("url")) for t in rich]

children = lambda bid: paged("GET", f"/blocks/{bid}/children")
query    = lambda dbid: paged("POST", f"/databases/{dbid}/query")

def append(bid, blocks, after=None):                           # 블록 추가 (after: 그 블록 바로 뒤에 삽입)
    out = []
    for i in range(0, len(blocks), 90):
        part = blocks[i:i + 90]; n = len(part)
        r = req("PATCH", f"/blocks/{bid}/children", {"children": part, **({"after": after} if after else {})})["results"]
        if len(r) != n:                                        # 응답이 새 블록만이 아닐 때 → 위치로 다시 찾기
            kids = children(bid); ids = [b["id"] for b in kids]
            r = kids[ids.index(after) + 1: ids.index(after) + 1 + n] if after else kids[-n:]
        out += r; after = r[-1]["id"] if after else None
    return out

### 4. 동기화: 구조가 같으면 내용만 수정, 다르면 지우고 새로 만듦
TEXT = {"paragraph", "heading_2", "heading_3", "bulleted_list_item", "quote", "callout"}
STOP = {"heading_1", "heading_2", "child_page", "child_database"}  # 섹션 경계

def _same(cur, want):
    if len(cur) != len(want): return False
    for c, w in zip(cur, want):
        if c["type"] != w["type"]: return False
        if c["type"] == "table" and c["table"]["table_width"] != w["table"]["table_width"]: return False
    return True

def _update(c, w):
    t = c["type"]
    if t == "toggle":                                          # 토글: 제목 수정 + 안쪽 블록도 같은 방식으로 동기화
        if sig(c[t]["rich_text"]) != sig(w[t]["rich_text"]): req("PATCH", f"/blocks/{c['id']}", {t: {"rich_text": w[t]["rich_text"]}})
        sync_blocks(c["id"], children(c["id"]), w[t]["children"], None)
    elif t in TEXT and sig(c[t]["rich_text"]) != sig(w[t]["rich_text"]):
        req("PATCH", f"/blocks/{c['id']}", {t: {"rich_text": w[t]["rich_text"]}})
    elif t == "image" and c["image"].get("external", {}).get("url") != w["image"]["external"]["url"]:
        req("PATCH", f"/blocks/{c['id']}", {"image": {"external": w["image"]["external"]}})
    elif t == "table":                                         # 표 블록은 그대로, 행 내용만 갱신
        cur, want = children(c["id"]), w["table"]["children"]
        for r0, r1 in zip(cur, want):
            if [sig(x) for x in r0["table_row"]["cells"]] != [sig(x) for x in r1["table_row"]["cells"]]:
                req("PATCH", f"/blocks/{r0['id']}", {"table_row": r1["table_row"]})
        if len(want) > len(cur): append(c["id"], want[len(cur):])
        for r0 in cur[len(want):]: req("DELETE", f"/blocks/{r0['id']}")

def sync_blocks(parent, cur, want, after):
    if _same(cur, want):
        for c, w in zip(cur, want): _update(c, w)
    else:
        for c in cur: req("DELETE", f"/blocks/{c['id']}")
        if want: append(parent, want, after=after)

def sync_section(page, title, want):                           # 제목(heading_2) 아래 내용을 want로 맞춤
    kids = children(page)
    i = next((k for k, b in enumerate(kids) if b["type"] == "heading_2" and plain(b) == title), None)
    if i is None:                                              # 섹션이 없으면 데이터베이스 제목 바로 앞에 새로 만듦
        from config import SEC
        j = next((k for k, b in enumerate(kids) if b["type"] == "heading_2" and plain(b) == SEC["db"]), len(kids))
        hb = append(page, [h2(title)], after=kids[j - 1]["id"] if j else None)[0]
        return append(page, want, after=hb["id"]) if want else None
    end = next((k for k in range(i + 1, len(kids)) if kids[k]["type"] in STOP), len(kids))
    sync_blocks(page, kids[i + 1:end], want, kids[i]["id"])

### 5. 페이지 · 데이터베이스 찾기
def find_page(title):
    if os.getenv("NOTION_PAGE_ID"): return os.environ["NOTION_PAGE_ID"]
    hits = [p for p in req("POST", "/search", {"query": title, "filter": {"property": "object", "value": "page"}})["results"]
            if p.get("parent", {}).get("type") != "database_id"
            and "".join(t["plain_text"] for t in p.get("properties", {}).get("title", {}).get("title", [])) == title]
    if not hits: raise SystemExit(f"❌ '{title}' 페이지를 못 찾음 → 노션 페이지의 ••• > 연결(Connections)에 통합을 추가했는지 확인")
    return hits[0]["id"]

def child_dbs(page):                                            # {DB 제목: DB id}
    return {b["child_database"]["title"]: b["id"] for b in children(page) if b["type"] == "child_database"}

def child_page(page, title):
    return next((b["id"] for b in children(page) if b["type"] == "child_page" and b["child_page"]["title"] == title), None)

### 6. 속성 값 읽기
def val(page, name):
    p = page["properties"].get(name)
    if not p: return None
    t = p["type"]
    if t in ("title", "rich_text"): return "".join(x.get("plain_text", x.get("text", {}).get("content", "")) for x in p[t])
    if t == "number":   return p["number"]
    if t == "select":   return (p["select"] or {}).get("name")
    if t == "date":     return (p["date"] or {}).get("start")
    if t == "relation": return [x["id"] for x in p["relation"]]
    return None
