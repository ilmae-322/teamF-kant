"""공통 HTTP 호출 예시. 인증은 n8n Credential에서 동일 헤더로 설정.
유료 요청과 업로드는 이 함수에서 무조건 재시도하지 않는다.
"""
import os
import httpx

PATHS = {"save-products", "get-products", "update-results", "generate-video",
         "check-video-status", "save-video"}

def call_n8n(path: str, payload: dict) -> dict:
    if path not in PATHS:
        raise ValueError("허용되지 않은 n8n 경로")
    url = os.environ["N8N_URL"].rstrip("/")
    token = os.environ["N8N_TOKEN"]
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0)) as client:
        response = client.post(f"{url}/webhook/{path}", json=payload,
                               headers={"X-Webhook-Token": token})
        response.raise_for_status()
        result = response.json()
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError("n8n 작업 실패: operation_id로 대조 필요")
    if result.get("operation_id") != payload.get("operation_id"):
        raise RuntimeError("n8n 작업 ID 불일치")
    return result["data"]
