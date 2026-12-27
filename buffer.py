import json, os, urllib.request, urllib.error
K = os.environ.get("BUFFER_API_KEY", "").strip()
def q(text):
    r = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": text}).encode(),
        headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json", "User-Agent": "auto-youtube"})
    try: return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e: return {"error": f"{e.code} {e.read()[:500].decode(errors='replace')}".replace(K, "***")}
def t(x):
    while x and not x.get("name"): x = x.get("ofType")
    return (x or {}).get("name")
F = "name type { name kind ofType { name kind ofType { name kind ofType { name } } } }"
s = q('query { __schema { queryType { fields { name args { %s } %s } } } }' % (F, F))
for f in s["data"]["__schema"]["queryType"]["fields"]: print("CONSULTA", f["name"], t(f["type"]), [(a["name"], t(a["type"])) for a in f["args"]])
n = q('query { __schema { types { name } } }')
names = [x["name"] for x in n["data"]["__schema"]["types"]]
print("TIPOS", [x for x in names if any(k in x.lower() for k in ("metric", "analytic", "insight", "statistic"))])
for name in ["Post", "PostsInput", "PostsFiltersInput"] + [x for x in names if any(k in x.lower() for k in ("metric", "analytic", "insight", "statistic"))][:14]:
    z = (q('query { __type(name: "%s") { fields { %s } inputFields { %s } enumValues { name } } }' % (name, F, F)).get("data") or {}).get("__type") or {}
    print("TIPO", name, [(f["name"], t(f["type"])) for f in (z.get("fields") or z.get("inputFields") or [])], [e["name"] for e in z.get("enumValues") or []][:60])
