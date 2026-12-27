import base64, json, os, pathlib, time
from google import genai
out = pathlib.Path("voces"); out.mkdir(exist_ok=True)
c = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
log = {}
def safe(e): return f"{type(e).__name__}: {str(e)[:400]}".replace(os.environ["GEMINI_API_KEY"], "***")
try:
    r = c.voices.list(language_code=["es-ES"], page_size=200)
    log["biblioteca"] = [{k: v for k, v in x.model_dump(mode="json").items() if v and k != "sample_audio"} for x in (r.voices or [])]
except Exception as e: log["biblioteca"] = safe(e)
TEXT = ("Mi padre dejaba cada noche la luz del portal encendida. <short pause> Yo creía que era un despiste. "
        "El día que me fui de casa, siguió haciéndolo. Y al año siguiente, también. <short pause> "
        "Ayer volví, muy tarde, sin avisar. La luz estaba encendida. <long pause> "
        "Entonces lo entendí. No era un despiste. Era su manera de esperarme.")
STYLE = "calmada, melancólica y tierna, conteniendo la emoción, como un recuerdo que duele y a la vez consuela; despacio, con pausas"
VOICES = {
  "a_abuelo": ("Narrador a media luz", "Hombre español de unos 65 años, de Castilla, con voz muy grave, cálida y aterciopelada, algo rota por los años. Habla castellano de España, despacio y cerca del micrófono, con pena serena."),
  "b_actor": ("Actor de doblaje", "Actor de doblaje español de unos 50 años, de Madrid, con voz de barítono profunda, limpia y envolvente. Castellano de España con dicción perfecta, íntimo y conmovido, como quien narra una película triste."),
  "c_padre": ("Padre que recuerda", "Hombre español de unos 40 años, de Valladolid, con voz grave, suave y muy humana. Castellano de España, casi en un susurro, tierno y melancólico, a punto de emocionarse."),
}
for key, (name, desc) in VOICES.items():
    try:
        v = c.voices.create(store=True, voice={"model": "gemini-3.8-flash-tts", "type": "prompted", "display_name": name,
                            "gender": "male", "language_code": "es-ES", "prompted": {"input": desc}})
        log[key] = {"id": v.id}
        if v.sample_audio and v.sample_audio.data:
            d = v.sample_audio.data; (out / f"{key}_previa.wav").write_bytes(base64.b64decode(d) if isinstance(d, str) else d)
    except Exception as e: log[key] = {"error_crear": safe(e)}; continue
    for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        try:
            time.sleep(22)
            r = c.models.generate_content(model=model, contents=[{"role": "user", "parts": [{"text": TEXT, "speech_metadata": {"style": STYLE}}]}],
                config={"response_modalities": ["AUDIO"], "speech_config": {"voice_config": {"voice": v.id}}})
            p = r.candidates[0].content.parts[0].inline_data
            (out / f"{key}.wav").write_bytes(p.data); log[key] |= {"mime": p.mime_type, "model": model}; break
        except Exception as e: log[key][f"error_{model}"] = safe(e)
(out / "voces.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in log.items() if k != "biblioteca"}, ensure_ascii=False, indent=1))
