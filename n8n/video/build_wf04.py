"""WF04.json(운영 경로 generate-video)을 WF04.json 모의 노드와 WF04-dev.json 실제 제출 노드로 만든다.

mode = live 요청만 실제 경로(승인 검증 → 임시 한도 → GPT 띄어쓰기 정리 → Higgsfield 1건 제출)로 보내고,
나머지는 기존 모의 경로로 보낸다. 한도(LIMITS)는 WF04-dev의 '승인 요청 검증' 노드에 있다.

    python n8n/video/build_wf04.py
"""
import copy
import json
from pathlib import Path

HERE = Path(__file__).parent
DEV, PROD = HERE / "WF04-dev.json", HERE / "WF04.json"
ENTRY, MOCK_CHECK, ROUTE = "POST generate-video", "승인 정보와 장면 길이 검사", "실제 제출 요청인가?"
MOCK_KEEP = {"직접 테스트", "가상 상품 예시", ENTRY, MOCK_CHECK, "결과 반환"}
DEV_SKIP = {"직접 테스트", "가상 상품 예시", "제작 요청 · dev", "테스트 안내", "통합 안내"}
RENAME = {"결과 반환": "제출 결과 반환"}
LIVE_FIRST = "승인 요청 검증"

NOTE = """## WF04 · generate-video (운영 경로)
mode = mock → 모의 제출 (외부 호출 없음, 기존 시험 그대로)
mode = live → 승인 검증 → 임시 한도 → GPT 띄어쓰기 정리 → Higgsfield 1건 제출

임시 한도: 4초 · 480p · 최대 12크레딧 · 작업당 1번 생성 ('승인 요청 검증'의 LIMITS)
백엔드가 claimed_operation_id로 한 번만 보낸다고 기록한 요청만 받는다. 실패해도 다시 보내지 않는다.
실제 노드는 WF04-dev와 같다. 수정은 WF04-dev에서 하고 build_wf04.py로 다시 만든다.
켜기 전에: Webhook Header Auth, OpenAI, Higgsfield MCP 자격증명 지정."""


def build() -> dict:
    dev = json.loads(DEV.read_text(encoding="utf-8"))
    prod = json.loads(PROD.read_text(encoding="utf-8"))
    mock_nodes = [n for n in prod["nodes"] if n["name"] in MOCK_KEEP]
    note = next(n for n in prod["nodes"] if n["name"] == "테스트 안내")
    note = {**note, "parameters": {**note["parameters"], "content": NOTE, "height": 260}}
    route = {
        "id": "6d9c4c2e-755a-4c3e-bb04-000000000020", "name": ROUTE,
        "type": "n8n-nodes-base.if", "typeVersion": 2.2, "position": [-160, 210],
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [{"id": "6d9c4c2e-755a-4c3e-bb04-000000000021",
                                "leftValue": "={{ $json.body?.mode }}", "rightValue": "live",
                                "operator": {"type": "string", "operation": "equals"}}],
                "combinator": "and"},
            "options": {}},
    }

    live_nodes = []
    for node in dev["nodes"]:
        if node["name"] in DEV_SKIP:
            continue
        node = copy.deepcopy(node)
        node["name"] = RENAME.get(node["name"], node["name"])
        node["id"] = "6d9c4c2e-755a-4c3e-bb04-1" + node["id"][-11:]
        x, y = node["position"]
        node["position"] = [x + 90, y + 700]
        live_nodes.append(node)
    live_connections = {}
    for source, value in dev["connections"].items():
        if source in DEV_SKIP:
            continue
        value = copy.deepcopy(value)
        for output in value["main"]:
            for target in output:
                target["node"] = RENAME.get(target["node"], target["node"])
        live_connections[RENAME.get(source, source)] = value

    link = lambda *targets: {"main": [[{"node": t, "type": "main", "index": 0}] for t in targets]}
    connections = {k: v for k, v in prod["connections"].items() if k in MOCK_KEEP}
    connections[ENTRY] = link(ROUTE)
    connections[ROUTE] = link(LIVE_FIRST, MOCK_CHECK)  # true = live, false = mock
    connections.update(live_connections)
    settings = {**prod.get("settings", {}), "saveDataErrorExecution": "all"}
    return {**prod, "name": "D · WF04 · generate-video", "active": False,
            "nodes": mock_nodes + [note, route] + live_nodes, "connections": connections,
            "settings": settings}


if __name__ == "__main__":
    PROD.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", PROD)
