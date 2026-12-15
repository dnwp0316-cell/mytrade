#########################
### 차트 이미지를 mychart(public) 저장소에 덮어쓰기 ###
#########################

import os, base64, requests
from config import CHART_REPO, CHART_BRANCH

def push(path, data, stamp):
    """같은 경로에 덮어쓰고, 끝에 실행 시각을 붙인 공개 링크 반환 (토큰 없으면 None)"""
    token = os.getenv("GH_CHART_TOKEN")
    if not token: print(f"ℹ️ GH_CHART_TOKEN 없음 → {path} 는 out/ 에만 저장"); return None
    url = f"https://api.github.com/repos/{CHART_REPO}/contents/{path}"
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    old = requests.get(url, headers=h, params={"ref": CHART_BRANCH}, timeout=30)
    body = {"message": f"chart: {path} ({stamp} KST)", "content": base64.b64encode(data).decode(), "branch": CHART_BRANCH}
    if old.ok: body["sha"] = old.json()["sha"]                  # 기존 파일이 있으면 sha 필요
    r = requests.put(url, headers=h, json=body, timeout=60)
    if not r.ok: raise RuntimeError(f"GitHub 업로드 실패 {path}: {r.status_code} {r.text[:300]}")
    t = stamp.replace("-", "").replace(":", "").replace(" ", "")
    return f"https://raw.githubusercontent.com/{CHART_REPO}/{CHART_BRANCH}/{path}?t={t}"
