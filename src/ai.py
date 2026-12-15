#########################
### AI 투자 리포트 (Gemini API) ###
#########################
# GEMINI_API_KEY가 있으면 지표 요약(JSON)을 보내 한국어 리포트를 받고, 없거나 실패하면 None → 규칙 기반 리포트 사용
# 모델 이름이 바뀌어도 동작하도록: 설정한 모델 → 실패 시 내 키로 쓸 수 있는 flash 모델 목록을 조회해 차례로 시도

import os, json, requests
from config import AI_MODELS

API = "https://generativelanguage.googleapis.com/v1beta"
PROMPT = """너는 대학생 투자자의 개인 투자 대시보드에 매시간 코멘트를 쓰는 투자 코치야.
아래 JSON은 지금 시점의 실제 계산 결과야. 이 숫자만 근거로 한국어 5~7문장의 리포트를 써 줘.
문체: 모든 문장을 '~임', '~함', '~필요' 같은 간결한 명사형(개조식)으로 끝낼 것 (예: '코스피200보다 4.7%p 앞섬', '리밸런싱 필요함').
- 1문장: 전체 성과 한 줄 요약 (총수익률, 같은 금액을 지수에 넣었을 때와 비교)
- 2~3문장: 위험(최대낙폭·변동성·베타)과 환율 효과가 무엇을 뜻하는지 초보자도 이해하게
- 1~2문장: 리밸런싱·손절 라인 점검 결과와 다음 달 할 일
- 마지막 1문장: 투자 원칙(분산·분할·장기 적립식)과 연결한 한 마디
규칙: JSON에 없는 숫자는 만들지 말 것. 특정 종목 매수·매도를 권유하지 말 것. 제목·목록·마크다운 없이 평문 한 단락.

{data}"""

def _models(key):                                               # 내 키로 generateContent 가능한 flash 모델 (최신순)
    try:
        r = requests.get(f"{API}/models", headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=20)
        ms = [m["name"].split("/")[-1] for m in r.json().get("models", [])
              if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
              and not any(x in m["name"] for x in ("image", "tts", "audio", "live", "embedding"))]
        return sorted(ms, reverse=True)[:4]
    except Exception as e:
        print(f"⚠️ Gemini 모델 목록 조회 실패: {e}"); return []

def report(data):
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key: return None
    body = {"contents": [{"parts": [{"text": PROMPT.format(data=json.dumps(data, ensure_ascii=False, indent=1, default=str))}]}],
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 8192}}   # 생각(thinking) 토큰까지 넉넉히
    tried = []
    for model in AI_MODELS + ["__list__"]:
        for m in (_models(key) if model == "__list__" else [model]):
            if m in tried: continue
            tried.append(m)
            try:
                r = requests.post(f"{API}/models/{m}:generateContent", headers={"x-goog-api-key": key}, json=body, timeout=90)
                if not r.ok: print(f"⚠️ Gemini {m}: {r.status_code} {r.text[:300]}"); continue
                cand = (r.json().get("candidates") or [{}])[0]
                text = " ".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought")).strip()
                if text: print(f"🧠 Gemini {m} 리포트 작성"); return text[:1900], m
                print(f"⚠️ Gemini {m}: 빈 응답 (finishReason={cand.get('finishReason')})")
            except Exception as e:
                print(f"⚠️ Gemini {m} 실패: {e}")
    print(f"⚠️ Gemini 모두 실패 (시도: {', '.join(tried)}) → 규칙 기반 리포트 사용")
    return None
