import json, os, urllib.request, urllib.parse
from pathlib import Path
from thumbnail import build_story_thumbnail
K=os.environ["PIXABAY_API_KEY"]; F=Path("mini/CrimsonText-SemiBold.ttf"); O=Path("fotos"); O.mkdir(exist_ok=True)
def get(u): return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent":"Mozilla/5.0"}), timeout=60).read()
for q,t in (("old woman window","Nadie fue a buscarla"),("elderly man alone bench","Siempre ponía un plato de más"),("sad woman letter","Tarde, papá"),("old man hands","La llamada que no contestó"),("empty chair kitchen","El sitio de Julián")):
    hits=json.loads(get("https://pixabay.com/api/?"+urllib.parse.urlencode({"key":K,"q":q,"image_type":"photo","orientation":"horizontal","min_width":1280,"per_page":6,"safesearch":"true"})))["hits"]
    print(q,len(hits))
    for i,h in enumerate(hits[:2]):
        p=O/"f.jpg"; p.write_bytes(get(h["largeImageURL"])); build_story_thumbnail(p,t,F,O/f"{q.replace(' ','_')}_{i}.jpg","Historia completa")
(O/"f.jpg").unlink()
