import json
import secrets
import uuid
from pathlib import Path

base = Path("artifacts/clock")
base.mkdir(mode=0o700, parents=True, exist_ok=True)
token = base / "token"
if not token.exists():
    token.write_text(secrets.token_hex(32))
token.chmod(0o600)
cred = dict(
    id="CommerceDailyKey",
    name="Local A sync",
    type="httpHeaderAuth",
    data=dict(name="X-Sync-Key", value=token.read_text()),
)
(base / "cred.json").write_text(json.dumps([cred]))
(base / "cred.json").chmod(0o600)
name = "매일 13시 KST"


def node(label, kind, ver, x, params, **kwargs):
    return dict(
        name=label,
        type="n8n-nodes-base." + kind,
        typeVersion=ver,
        position=[x, 0],
        id=str(uuid.uuid4()),
        parameters=params,
        **kwargs,
    )


wf = dict(
    id="CommerceDaily0900",
    name="쿠팡 베스트 → Google Sheets · 매일 13:00 KST",
    active=False,
    settings=dict(timezone="Asia/Seoul", executionOrder="v1", executionTimeout=240),
    nodes=[
        node(
            name,
            "scheduleTrigger",
            1.2,
            0,
            {
                "rule": {
                    "interval": [
                        {"field": "cronExpression", "expression": "0 0 13 * * *"}
                    ]
                }
            },
        ),
        node(
            "당일 수집 · 중복 검사 · 시트 동기화 및 대조",
            "httpRequest",
            4.2,
            320,
            dict(
                method="POST",
                url="http://127.0.0.1:18749/daily",
                authentication="genericCredentialType",
                genericAuthType="httpHeaderAuth",
                options={"timeout": 210000},
            ),
            credentials={"httpHeaderAuth": dict(id=cred["id"], name=cred["name"])},
        ),
    ],
    connections={
        name: {
            "main": [
                [
                    {
                        "node": "당일 수집 · 중복 검사 · 시트 동기화 및 대조",
                        "type": "main",
                        "index": 0,
                    }
                ]
            ]
        }
    },
)
wf["nodes"].append(node("수동 검증", "executeWorkflowTrigger", 1, -260, {}))
wf["connections"]["수동 검증"] = wf["connections"][name]
Path("n8n/daily-1300.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2))
