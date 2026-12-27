import base64, json, os, pathlib, time, urllib.request, urllib.error
K = os.environ["GEMINI_API_KEY"]
out = pathlib.Path("voces"); out.mkdir(exist_ok=True); log = {}
def rest(path, body):
    q = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/" + path, data=json.dumps(body).encode(),
                               headers={"x-goog-api-key": K, "Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(q, timeout=180))
    except urllib.error.HTTPError as e: return {"error": f"{e.code} {e.read()[:700].decode(errors='replace')}".replace(K, "***")}
TEXT = ("Mi padre dejaba cada noche la luz del portal encendida. <short pause> Yo creía que era un despiste. "
        "El día que me fui de casa, siguió haciéndolo. Y al año siguiente, también. <short pause> "
        "Ayer volví, muy tarde, sin avisar. La luz estaba encendida. <long pause> "
        "Entonces lo entendí. No era un despiste. Era su manera de esperarme.")
STYLE = "melancólico, tierno y muy calmado, conteniendo la emoción, despacio y con pausas"
def speak(key, voice):
    for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        time.sleep(21)
        r = rest(f"models/{model}:generateContent", {"contents": [{"role": "user", "parts": [{"text": TEXT, "speechMetadata": {"style": STYLE}}]}],
                 "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"voice": voice}}}})
        try:
            p = r["candidates"][0]["content"]["parts"][0]["inlineData"]
            data = base64.b64decode(p["data"]); (out / f"{key}.wav").write_bytes(data)
            log[key] = log.get(key, {}) | {"voz": voice, "mime": p["mimeType"], "model": model, "bytes": len(data), "uso": r.get("usageMetadata")}; return
        except (KeyError, IndexError): log[key] = log.get(key, {}) | {f"error_{model}": str(r)[:700]}
for key, name, desc in (
  ("1_a_medida_mayor", "Narrador a media luz", "Hombre español de unos 65 años, de Castilla, con voz muy grave, cálida y aterciopelada, algo rota por los años. Habla castellano de España, despacio y cerca del micrófono, con pena serena."),
  ("2_a_medida_actor", "Actor de doblaje", "Actor de doblaje español de unos 50 años, de Madrid, con voz de barítono profunda, limpia y envolvente. Castellano de España, íntimo y conmovido, como quien narra una película triste.")):
    r = rest("voices", {"store": True, "voice": {"model": "gemini-3.8-flash-tts", "type": "prompted", "display_name": name, "gender": "male", "language_code": "es-ES", "prompted": {"input": desc}}})
    vid = r.get("id") or (r.get("voice") or {}).get("id"); log[key] = {"crear": {k: v for k, v in r.items() if "audio" not in k.lower()}}
    if vid: speak(key, vid)
for key, voice in (("3_grave_59", "es-es-assistant-3"), ("4_radio_51", "es-es-podcaster-7"), ("5_consuelo_46", "es-es-advisor-8")): speak(key, voice)
(out / "voces.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
