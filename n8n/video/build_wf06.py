"""WF06.json(운영 경로 save-video)을 WF06-dev.json에서 다시 만든다.

실제 저장·보상 노드는 WF06-dev와 똑같이 복사하고, 웹훅만 운영 경로를 쓴다.
mode가 live가 아닌 요청은 기존 모의 저장으로 보낸다. 그래서 모의 시험은 그대로 돈다.

    python n8n/video/build_wf06.py
"""
import copy
import json
from pathlib import Path

HERE = Path(__file__).parent
DEV, PROD = HERE / "WF06-dev.json", HERE / "WF06.json"
DEV_ENTRY = "승인된 MP4 받기"
ENTRY, MOCK_CHECK, ROUTE = "POST save-video", "영상 승인과 해시 대조", "실제 저장 요청인가?"
LIVE_FIRST = "보상 요청인가?"  # WF06-dev's first node after its webhook
MOCK_KEEP = {"직접 테스트", "가상 상품 예시", ENTRY, MOCK_CHECK, "결과 반환"}

NOTE = """## WF06 · save-video (운영 경로)
mode = mock → 모의 저장 (외부 호출 없음, 기존 시험 그대로)
mode = live → 실제 Drive 저장 + 재조회 해시 대조 + 영상 정보 파일
mode = live, action = compensate → 저장한 파일을 Drive 휴지통으로

실제 노드는 WF06-dev와 같다. 수정은 WF06-dev에서 하고 build_wf06.py로 다시 만든다.
켜기 전에: Webhook Header Auth, Drive 노드 4개의 자격증명과 폴더 ID, Higgsfield 자격증명 지정."""


def build() -> dict:
    dev = json.loads(DEV.read_text(encoding="utf-8"))
    prod = json.loads(PROD.read_text(encoding="utf-8"))
    mock_nodes = [n for n in prod["nodes"] if n["name"] in MOCK_KEEP]
    note = next(n for n in prod["nodes"] if n["name"] == "테스트 안내")
    note = {**note, "parameters": {**note["parameters"], "content": NOTE, "height": 260}}

    route = {
        "id": "6d9c4c2e-755a-4c3e-bb06-000000000020", "name": ROUTE,
        "type": "n8n-nodes-base.if", "typeVersion": 2.2, "position": [-160, 210],
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [{"id": "6d9c4c2e-755a-4c3e-bb06-000000000021",
                                "leftValue": "={{ $json.body?.mode }}", "rightValue": "live",
                                "operator": {"type": "string", "operation": "equals"}}],
                "combinator": "and"},
            "options": {}},
    }
    live_nodes = []
    for node in dev["nodes"]:
        if node["name"] == DEV_ENTRY:
            continue
        node = copy.deepcopy(node)
        node["id"] = "6d9c4c2e-755a-4c3e-bb06-1" + node["id"][-11:]
        x, y = node["position"]
        node["position"] = [x + 90, y + 700]
        live_nodes.append(node)

    link = lambda *targets: {"main": [[{"node": t, "type": "main", "index": 0}] for t in targets]}
    connections = {k: v for k, v in prod["connections"].items() if k in MOCK_KEEP}
    connections[ENTRY] = link(ROUTE)
    connections[ROUTE] = link(LIVE_FIRST, MOCK_CHECK)  # true = live, false = mock
    connections.update({k: copy.deepcopy(v) for k, v in dev["connections"].items() if k != DEV_ENTRY})

    settings = {**prod.get("settings", {}), "saveDataErrorExecution": "all"}
    return {**prod, "name": "D · WF06 · save-video", "active": False,
            "nodes": mock_nodes + [note, route] + live_nodes, "connections": connections,
            "settings": settings}


if __name__ == "__main__":
    PROD.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", PROD)
