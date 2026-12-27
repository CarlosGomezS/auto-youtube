import json, os, urllib.request, urllib.error
K = os.environ.get("BUFFER_API_KEY", "").strip()
def q(text):
    r = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": text}).encode(),
        headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json", "User-Agent": "auto-youtube"})
    try: return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e: return {"error": f"{e.code} {e.read()[:500].decode(errors='replace')}".replace(K, "***")}
T = "name kind ofType { name kind ofType { name kind ofType { name kind } } }"
def nm(t):
    while t.get("ofType"): t = dict(t["ofType"], nn=t.get("nn") or t["kind"] == "NON_NULL")
    return str(t["name"]) + ("!" if t.get("nn") else "")
r = q("{ __schema { mutationType { fields { name args { name type { %s } } type { %s } } } } }" % (T, T))
for f in r["data"]["__schema"]["mutationType"]["fields"]:
    print("MUT", f["name"], [(a["name"], nm(a["type"])) for a in f["args"]], nm(f["type"]))
for t in ("EditPostInput", "UpdatePostInput", "DeletePostInput", "DeletePostPayload", "CreatePostInput", "PostActionPayload", "EditPostPayload", "Channel", "ShareMode"):
    d = (q('{ __type(name: "%s") { name inputFields { name type { %s } } fields { name type { %s } } possibleTypes { name } enumValues { name } } }' % (t, T, T)).get("data") or {}).get("__type")
    if d: print("TIPO", t, [(x["name"], nm(x["type"])) for x in (d["inputFields"] or d["fields"] or [])], [x["name"] for x in d["possibleTypes"] or d["enumValues"] or []])
