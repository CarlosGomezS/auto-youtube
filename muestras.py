import json, os, pathlib, time, urllib.request, urllib.error
from google import genai
K = os.environ["GEMINI_API_KEY"]
out = pathlib.Path("voces"); out.mkdir(exist_ok=True)
c = genai.Client(api_key=K); log = {}
def safe(e): return f"{type(e).__name__}: {str(e)[:500]}".replace(K, "***")
def rest(path, body=None):
    q = urllib.request.Request("https://generativelanguage.googleapis.com/" + path, data=json.dumps(body).encode() if body else None,
                               headers={"x-goog-api-key": K, "Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(q, timeout=120))
    except urllib.error.HTTPError as e: return {"error": f"{e.code} {e.read()[:300].decode(errors='replace')}".replace(K, "***")}
r = rest("v1beta/voices?language_code=es-ES&page_size=200"); log["lista"] = r if "error" in r else [{k: v for k, v in x.items() if "audio" not in k.lower()} for x in r.get("voices", [])]
r = rest("v1beta/models?pageSize=1000"); log["tts"] = r if "error" in r else [m["name"] for m in r["models"] if "tts" in m["name"]]
TEXT = ("Mi padre dejaba cada noche la luz del portal encendida. <short pause> Yo creía que era un despiste. "
        "El día que me fui de casa, siguió haciéndolo. Y al año siguiente, también. <short pause> "
        "Ayer volví, muy tarde, sin avisar. La luz estaba encendida. <long pause> "
        "Entonces lo entendí. No era un despiste. Era su manera de esperarme.")
STYLE = "calmada, melancólica y tierna, conteniendo la emoción, como un recuerdo que duele y a la vez consuela; despacio, con pausas, en castellano de España"
for voice in ("Algieba", "Algenib", "Enceladus", "Charon"):
    log[voice] = {}
    for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"):
        try:
            time.sleep(21)
            part = {"text": TEXT, "speech_metadata": {"style": STYLE}} if "3.8" in model else {"text": f"Lee con voz {STYLE}:\n{TEXT.replace('<', '[').replace('>', ']')}"}
            r = c.models.generate_content(model=model, contents=[{"role": "user", "parts": [part]}],
                config={"response_modalities": ["AUDIO"], "speech_config": {"voice_config": {"voice": voice} if "3.8" in model else {"prebuilt_voice_config": {"voice_name": voice}}}})
            p = r.candidates[0].content.parts[0].inline_data
            (out / f"{voice}.wav").write_bytes(p.data); log[voice] |= {"mime": p.mime_type, "model": model, "bytes": len(p.data)}; break
        except Exception as e: log[voice][f"error_{model}"] = safe(e)
(out / "voces.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
