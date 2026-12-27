import json, os, urllib.request, urllib.error
K = os.environ.get("BUFFER_API_KEY", "").strip()
def q(text):
    r = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": text}).encode(),
        headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json", "User-Agent": "auto-youtube"})
    try: return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e: return {"error": f"{e.code} {e.read()[:500].decode(errors='replace')}".replace(K, "***")}

o = q("query { account { organizations { id } } }")["data"]["account"]["organizations"][0]["id"]
r = q('query { posts(first: 50, input: { organizationId: %s, filter: { status: [sent] } }) { edges { node { id channelService externalLink sentAt metricsUpdatedAt text metrics { type value unit } } } } }' % json.dumps(o))
print("RES", str(r)[:400] if not r.get("data") else "ok")
for e in (((r.get("data") or {}).get("posts") or {}).get("edges") or []):
    n = e["node"]; print("POST", n["id"], n["channelService"], n["externalLink"], n["sentAt"], n["metricsUpdatedAt"], n["text"][:40].replace("\n", " "), {m["type"]: m["value"] for m in n["metrics"] or []})
