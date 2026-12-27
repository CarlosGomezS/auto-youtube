import json, os, urllib.request, urllib.error
K = os.environ.get("BUFFER_API_KEY", "").strip()
print("CLAVE", "presente" if K else "FALTA")
def q(text):
    r = urllib.request.Request("https://api.buffer.com", data=json.dumps({"query": text}).encode(),
        headers={"Authorization": f"Bearer {K}", "Content-Type": "application/json", "User-Agent": "auto-youtube"})
    try: return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e: return {"error": f"{e.code} {e.read()[:400].decode(errors='replace')}".replace(K, "***")}
if K:
    a = q("query { account { organizations { id } } }"); print("CUENTA", "ok" if a.get("data") else a)
    try:
        o = a["data"]["account"]["organizations"][0]["id"]
        c = q('query { channels(input: { organizationId: %s }) { id name service type isDisconnected isLocked } }' % json.dumps(o))
        for x in (c.get("data") or {}).get("channels", []): print("CANAL", x["service"], x["name"], x["type"], "desconectado" if x["isDisconnected"] else "conectado", "bloqueado" if x["isLocked"] else "")
        if not c.get("data"):
            print("ERR", str(c)[:600]); c = q('query { channels(input: { organizationId: %s }) { id name service } }' % json.dumps(o))
            for x in (c.get("data") or {}).get("channels", []): print("CANAL", x["service"], x["name"])
    except Exception as e: print("FALLO", type(e).__name__)
    for t in ("CreatePostInput", "ShareMode", "PostType", "AssetInput", "VideoAssetInput", "TikTokPostMetadataInput", "InstagramPostMetadataInput", "PostInputMetaData", "SchedulingType"):
        s = q('query { __type(name: "%s") { inputFields { name type { name kind ofType { name kind ofType { name } } } } enumValues { name } } }' % t)
        print("TIPO", t, json.dumps((s.get("data") or {}).get("__type") or str(s)[:200])[:1800])
