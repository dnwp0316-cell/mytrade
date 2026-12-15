#########################
### AI 투자 리포트 (Gemini API) ###
#########################
# GEMINI_API_KEY가 있으면 지표 요약(JSON)을 보내 한국어 리포트를 받고, 없거나 실패하면 None → 규칙 기반 리포트 사용

import os, json, requests
from config import AI_MODELS, OWNER

PROMPT = """너는 대학생 {owner}의 개인 투자 대시보드에 매시간 코멘트를 쓰는 투자 코치야.
아래 JSON은 지금 시점의 실제 계산 결과야. 이 숫자만 근거로, 한국어 존댓말로 5~7문장의 리포트를 써 줘.
- 1문장: 전체 성과 한 줄 요약 (총수익률, 같은 금액을 지수에 넣었을 때와 비교)
- 2~3문장: 위험(최대낙폭·변동성·베타)과 환율 효과가 무엇을 뜻하는지 초보자도 이해하게
- 1~2문장: 리밸런싱·손절 라인 점검 결과와 다음 달 할 일
- 마지막 1문장: 투자 원칙(분산·분할·장기 적립식)과 연결한 한 마디
규칙: JSON에 없는 숫자는 만들지 말 것. 특정 종목 매수·매도를 권유하지 말 것. 제목·목록·마크다운 없이 평문 한 단락.

{data}"""

def report(data):
    key = os.getenv("GEMINI_API_KEY")
    if not key: return None
    body = {"contents": [{"parts": [{"text": PROMPT.format(owner=OWNER, data=json.dumps(data, ensure_ascii=False, indent=1))}]}],
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1200}}
    for model in AI_MODELS:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key}, json=body, timeout=60)
            if not r.ok: print(f"⚠️ Gemini {model}: {r.status_code} {r.text[:200]}"); continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = " ".join(p.get("text", "") for p in parts).strip()
            if text: return text[:1900], model
        except Exception as e:
            print(f"⚠️ Gemini {model} 실패: {e}")
    return None
