"""WF05.json(운영 경로 check-video-status)을 WF05.json 모의 노드와 WF05-dev.json 실제 조회 노드로 만든다.

mode = live 요청만 실제 Higgsfield 조회(job_status, 1회)로 보내고, 나머지는 기존 모의 조회로 보낸다.
실제 조회는 상태만 확인하고 완성 영상 주소(result_url)를 돌려준다. 영상 저장은 하지 않는다.
내려받기·해시·HITL 4 검수는 D 백엔드가 하고, 저장(WF06)은 HITL 4 승인 뒤에만 된다.

    python n8n/video/build_wf05.py
"""
import copy
import json
from pathlib import Path

HERE = Path(__file__).parent
DEV, PROD = HERE / "WF05-dev.json", HERE / "WF05.json"
ENTRY, MOCK_CHECK, ROUTE = "POST check-video-status", "작업 ID와 버전 검사", "실제 조회 요청인가?"
MOCK_KEEP = {"직접 테스트", "가상 상품 예시", ENTRY, MOCK_CHECK, "결과 반환"}
# WF05-dev nodes used for the live branch. Two names clash with mock nodes, so they are renamed.
DEV_SKIP = {"직접 테스트", "가상 상품 예시", ENTRY, "테스트 안내", "통합 안내"}
RENAME = {"작업 ID와 버전 검사": "실제 조회 요청 확인", "결과 반환": "조회 결과 반환"}
LIVE_FIRST = RENAME["작업 ID와 버전 검사"]

NOTE = """## WF05 · check-video-status (운영 경로)
mode = mock → 모의 조회 (외부 호출 없음, 기존 시험 그대로)
mode = live → Higgsfield job_status 1회 조회. 완성되면 result_url만 돌려준다 (저장 안 함)

영상은 D 백엔드가 내려받아 해시를 계산하고 HITL 4 검수로 넘긴다. 저장(WF06)은 HITL 4 승인 뒤에만.
실제 노드는 WF05-dev와 같다. 수정은 WF05-dev에서 하고 build_wf05.py로 다시 만든다.
켜기 전에: Webhook Header Auth, Higgsfield MCP 자격증명 지정."""


def rename_refs(text: str) -> str:
    for old, new in RENAME.items():
        text = text.replace(f"$('{old}')", f"$('{new}')")
    return text


def live_nodes_from(dev: dict) -> tuple[list, dict]:
    """WF05-dev's live nodes and connections with the clashing names renamed."""
    nodes = []
    for node in dev["nodes"]:
        if node["name"] in DEV_SKIP:
            continue
        node = copy.deepcopy(node)
        node["name"] = RENAME.get(node["name"], node["name"])
        if "jsCode" in node["parameters"]:
            node["parameters"]["jsCode"] = rename_refs(node["parameters"]["jsCode"])
        nodes.append(node)
    connections = {}
    for source, value in dev["connections"].items():
        if source in DEV_SKIP:
            continue
        value = copy.deepcopy(value)
        for output in value["main"]:
            for target in output:
                target["node"] = RENAME.get(target["node"], target["node"])
        connections[RENAME.get(source, source)] = value
    return nodes, connections


def build() -> dict:
    dev = json.loads(DEV.read_text(encoding="utf-8"))
    prod = json.loads(PROD.read_text(encoding="utf-8"))
    mock_nodes = [n for n in prod["nodes"] if n["name"] in MOCK_KEEP]
    note = next(n for n in prod["nodes"] if n["name"] == "테스트 안내")
    note = {**note, "parameters": {**note["parameters"], "content": NOTE, "height": 240}}

    route = {
        "id": "6d9c4c2e-755a-4c3e-bb05-000000000020", "name": ROUTE,
        "type": "n8n-nodes-base.if", "typeVersion": 2.2, "position": [-160, 210],
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [{"id": "6d9c4c2e-755a-4c3e-bb05-000000000021",
                                "leftValue": "={{ $json.body?.mode }}", "rightValue": "live",
                                "operator": {"type": "string", "operation": "equals"}}],
                "combinator": "and"},
            "options": {}},
    }
    live_nodes, live_connections = live_nodes_from(dev)
    for node in live_nodes:
        node["id"] = "6d9c4c2e-755a-4c3e-bb05-1" + node["id"][-11:]
        x, y = node["position"]
        node["position"] = [x + 90, y + 600]

    link = lambda *targets: {"main": [[{"node": t, "type": "main", "index": 0}] for t in targets]}
    connections = {k: v for k, v in prod["connections"].items() if k in MOCK_KEEP}
    connections[ENTRY] = link(ROUTE)
    connections[ROUTE] = link(LIVE_FIRST, MOCK_CHECK)  # true = live, false = mock
    connections.update(live_connections)

    settings = {**prod.get("settings", {}), "saveDataErrorExecution": "all"}
    return {**prod, "name": "D · WF05 · check-video-status", "active": False,
            "nodes": mock_nodes + [note, route] + live_nodes, "connections": connections,
            "settings": settings}


if __name__ == "__main__":
    PROD.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", PROD)
