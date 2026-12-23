"""Build inactive, credential-free n8n templates. Import only into a test instance."""

import itertools
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

root = Path(__file__).parent
columns = [
    "row_key",
    "job_id",
    "product_id",
    "rank",
    "name",
    "price_krw",
    "option_label",
    "product_url",
    "source_url",
    "image_url",
    "collected_at",
    "mode",
    "status",
    "script_version",
    "video_version",
    "drive_url",
    "day",
    "previous_rank",
    "delta",
    "streak",
    "score",
]
base = "https://sheets.googleapis.com/v4/spreadsheets/REPLACE_TEST_SHEET_ID/values"
read = base + "/Products!A:U"
common = """
const b=$('Input').first().json.body;
const rows=$input.first().json.values || [];
const columns=COLUMNS;
const check=(test)=>{if(!test)throw Error('Invalid operation or sheet state')};
check(JSON.stringify(rows[0])===JSON.stringify(columns));
check(/^[A-Za-z0-9_-]{1,128}$/.test(b.job_id||'') && ['mock','manual','live'].includes(b.mode));
check(b.operation_id && b.operation_id.startsWith(b.job_id+':'));
const indexes=new Map();
rows.slice(1).forEach((row,i)=>{check(row[0] && !indexes.has(row[0]));indexes.set(row[0],i+1)});
const success=data=>[{json:{ok:true,operation_id:b.operation_id,data}}];
""".replace("COLUMNS", json.dumps(columns))
save = """
check(Array.isArray(b.products) && b.products.length>0 && b.products.length<=100);
check(b.ranking===undefined || (Array.isArray(b.ranking) && b.products.length===b.ranking.length));
const batch=new Set();
const changes=b.products.map((p,i)=>{
 const key=b.job_id+':'+p.product_id, r=b.ranking===undefined ? {product_id:p.product_id,rank:p.rank} : b.ranking[i];
 check(p.product_id && !batch.has(key) && r.product_id===p.product_id && r.rank===p.rank);
 batch.add(key);
 const line=[key,b.job_id,p.product_id,p.rank,p.name,p.price_krw,p.option_label,p.product_url,p.source_url,p.image_url,p.collected_at,b.mode,'SAVED','','','',r.day,r.previous_rank,r.delta,r.streak,r.score].map(v=>v==null?'':String(v));
 const idx=indexes.get(key)??indexes.size+1;
 if(indexes.has(key)){
    check(line.every((v,j)=>(j>=12 && j<=15)||v===(rows[idx][j]??'')));
    for(let j=12;j<=15;j++)line[j]=rows[idx][j]??'';
 }
 indexes.set(key,idx);
 return {range:'Products!A'+(idx+1)+':U'+(idx+1),values:[line]};
});
"""
update = """
const r=b.result;
const key=b.job_id+':'+r.product_id;
const idx=indexes.get(key);
check(r.job_id===b.job_id && idx && rows[idx][11]===b.mode && r.drive_file_id && r.drive_url.startsWith('https://drive.google.com/'));
const line=['COMPLETED',String(r.script_version),String(r.video_version),r.drive_url];
check(rows[idx][12]==='SAVED'||line.every((v,j)=>v===rows[idx][12+j]));
const changes=[{range:'Products!M'+(idx+1)+':P'+(idx+1),values:[line]}];
"""
get = """
return success({products:rows.slice(1).filter(r=>r[1]===b.job_id&&r[11]===b.mode).map(r=>({
 product_id:r[2],rank:Number(r[3]),name:r[4],price_krw:r[5]?Number(r[5]):null,option_label:r[6]||null,
 product_url:r[7],source_url:r[8],image_url:r[9]||null,collected_at:r[10]}))});
"""
verify = """
const expected=$('Plan').first().json.data;
check(expected.length===changes.length);
for(let i=0;i<changes.length;i++){
 const change=changes[i],idx=indexes.get(change.values[0][0]);
 check(change.range===expected[i].range);
 check(change.values[0].every((v,j)=>v===(rows[INDEX]?.[j+OFFSET]??'')));
}
"""


def make(n, path):
    nodes = []

    def add(name, kind, version, params):
        nodes.append(
            {
                "name": name,
                "id": str(uuid5(NAMESPACE_URL, path + name)),
                "type": "n8n-nodes-base." + kind,
                "typeVersion": version,
                "position": [220 * len(nodes), 0],
                "parameters": params,
            }
        )

    add(
        "Input",
        "webhook",
        2,
        {
            "httpMethod": "POST",
            "path": path,
            "authentication": "headerAuth",
            "responseMode": "responseNode",
            "options": {},
        },
    )
    nodes[0]["webhookId"] = nodes[0]["id"]

    def http(name, url, **kwargs):
        add(
            name,
            "httpRequest",
            4.2,
            dict(
                url=url,
                authentication="predefinedCredentialType",
                nodeCredentialType="googleSheetsOAuth2Api",
                options={"timeout": 15000},
                **kwargs,
            ),
        )

    http("Read", read)
    if n == 2:
        add("Result", "code", 2, {"jsCode": common + get})
    else:
        action = save if n == 1 else update
        add(
            "Plan",
            "code",
            2,
            {
                "jsCode": common
                + action
                + "return [{json:{valueInputOption:'RAW',data:changes}}];"
            },
        )
        http(
            "Write",
            base + ":batchUpdate",
            method="POST",
            sendBody=True,
            specifyBody="json",
            jsonBody="={{ $json }}",
        )
        http("Readback", read)
        end = (
            "return success({saved_count:changes.length});"
            if n == 1
            else "return success({row_key:key,updated:true});"
        )
        check = verify.replace(
            "INDEX", "idx" if n == 1 else "indexes.get(key)"
        ).replace("OFFSET", "0" if n == 1 else "12")
        add("Result", "code", 2, {"jsCode": common + action + check + end})
    add(
        "Respond",
        "respondToWebhook",
        1.4,
        {"respondWith": "json", "responseBody": "={{ $json }}", "options": {}},
    )
    links = {
        a["name"]: {"main": [[{"node": b["name"], "type": "main", "index": 0}]]}
        for a, b in itertools.pairwise(nodes)
    }
    wf = {
        "name": f"WF0{n} {path}",
        "nodes": nodes,
        "connections": links,
        "active": False,
        "settings": {"executionOrder": "v1"},
    }
    (root / f"WF0{n}-{path}.json").write_text(
        json.dumps(wf, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    for i, path in enumerate(["save-products", "get-products", "update-results"], 1):
        make(i, path)
    (root / "Products-header.tsv").write_text("\t".join(columns) + "\n")
