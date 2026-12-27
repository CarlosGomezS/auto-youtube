import json, os, urllib.request, urllib.parse, urllib.error
i, s, t = (os.environ.get(n, "") for n in ("ID", "SECRETO", "TOKEN"))
yes = lambda x: "si" if x else "NO"
print("RES id es el de la captura:", yes(i.strip().startswith("351307092333-4udhq46oj6qjuqnpl4untjtp37ksadfm")))
print("RES id acaba bien:", yes(i.strip().endswith(".apps.googleusercontent.com")), "| sin espacios:", yes(i == i.strip()))
print("RES secreto con formato de Google:", yes(s.strip().startswith("GOCSPX-") and len(s.strip()) == 35), "| sin espacios:", yes(s == s.strip()))
print("RES token empieza por 1//:", yes(t.strip().startswith("1//")), "| largo normal:", yes(90 <= len(t.strip()) <= 120), "| sin espacios:", yes(len(t.split()) == 1 and t == t.strip()))
print("RES token es el de la primera captura:", yes(t.strip().startswith("1//04VmR2zz")))
def ask(url, data):
    try: urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode(data).encode()), timeout=30); return "ok"
    except urllib.error.HTTPError as e: return json.load(e).get("error")
# con un codigo inventado, Google dice invalid_client si ID y secreto no van juntos, e invalid_grant si si
print("RES id y secreto son pareja:", yes(ask("https://oauth2.googleapis.com/token", {"client_id": i.strip(), "client_secret": s.strip(), "code": "4/x", "grant_type": "authorization_code", "redirect_uri": "https://developers.google.com/oauthplayground"}) == "invalid_grant"))
print("RES token con id y secreto:", ask("https://oauth2.googleapis.com/token", {"client_id": i.strip(), "client_secret": s.strip(), "refresh_token": t.strip(), "grant_type": "refresh_token"}))
