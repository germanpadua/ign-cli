"""Sonda 04: descripciones de procesos de api-processes.idee.es (ids, entradas, salidas)."""
import sys, os, json, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_00_common import UA, TIMEOUT, SAMPLES

def get(url):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.status, r.read()

st, b = get("https://api-processes.idee.es/processes?f=json")
j = json.loads(b)
res = []
for p in j["processes"]:
    pid = p["id"]
    st2, b2 = get(f"https://api-processes.idee.es/processes/{pid}?f=json")
    d = json.loads(b2)
    ins = d.get("inputs", {})
    outs = d.get("outputs", {})
    print("=" * 70)
    print(f"{pid}  ({p.get('title')})  status={st2} bytes={len(b2)}")
    print("  desc:", p.get("description"))
    print("  jobControl:", p.get("jobControlOptions"), "version", p.get("version"))
    for k, v in (ins or {}).items():
        sch = v.get("schema", {})
        print(f"  IN  {k}: title={v.get('title')} minOccurs={v.get('minOccurs')} sch={json.dumps(sch, ensure_ascii=False)[:260]}")
    for k, v in (outs or {}).items():
        sch = v.get("schema", {})
        print(f"  OUT {k}: title={v.get('title')} sch={json.dumps(sch, ensure_ascii=False)[:260]}")
    res.append({"id": pid, "title": p.get("title"), "description": p.get("description"),
                "jobControlOptions": p.get("jobControlOptions"), "version": p.get("version"),
                "inputs": ins, "outputs": outs, "status": st2, "bytes": len(b2)})

with open(os.path.join(SAMPLES, "api_04_processes_desc.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print("guardado", len(res))
