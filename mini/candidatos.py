import io,json,os,re,time,urllib.parse,urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageDraw
K=os.environ["PIXABAY_API_KEY"]; Q=json.load(open("mini/busquedas.json"))
BAD=re.compile(r"green.?screen|chroma|cartoon|3d|animation|animated|anime|illustration|render|cgi|clip.?art|vector|drawing|fantasy|robot|emoji|mockup|template|background|abstract|dragon|horror|halloween|zombie|naruto|ai.generated|digital art|graphic",re.I)
def get(u):
    for t in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read()
        except Exception:
            if t==2: raise
            time.sleep(6)
def stems(t): return {w.rstrip("s") for w in re.findall(r"[a-z]+",t.lower()) if len(w)>2}
def api(kind,q):
    time.sleep(.62)
    p={"key":K,"q":q,"per_page":50,"safesearch":"true",**({"video_type":"film"} if kind=="v" else {"image_type":"photo","orientation":"horizontal","min_width":1280})}
    try: return json.loads(get(f"https://pixabay.com/api/{'videos/' if kind=='v' else ''}?"+urllib.parse.urlencode(p)))["hits"]
    except Exception as e: print(q,type(e).__name__); return []
memo={}
def cands(q,n):
    if q in memo: return memo[q]
    out=[]
    for kind in "vi":
        hs=[h for h in api(kind,q) if not BAD.search(h["tags"]) and not h.get("isAiGenerated")]
        if kind=="v": hs=[h for h in hs if h["duration"]>=5 and h["videos"]["tiny"]["width"]>h["videos"]["tiny"]["height"]]
        hs.sort(key=lambda h:-len(stems(q)&stems(h["tags"])))
        out.append([(kind+str(h["id"]),h["videos"]["tiny"]["thumbnail"] if kind=="v" else h["previewURL"].replace("_150.","_640.")) for h in hs[:n]])
    v,i=out; k=min(len(v),n*3//5); memo[q]=(v[:k]+i+v[k:])[:n]
    return memo[q]
def thumb(u):
    try: im=Image.open(io.BytesIO(get(u))).convert("RGB"); im.thumbnail((176,99)); return im
    except Exception: return None
rows=[(r["n"],r["t"],cands(r["q"],r.get("k",5))) for r in Q]
with ThreadPoolExecutor(12) as p: T=dict(zip([c[0] for r in rows for c in r[2]],p.map(thumb,[c[1] for r in rows for c in r[2]])))
json.dump({str(n):[c[0] for c in cs] for n,_,cs in rows},open("fotos/candidatos.json","w"))
# dos bloques de 5 por fila
W,H=176,116; per=28
for s in range(0,len(rows),per):
    sh=Image.new("RGB",(W*10+10,H*(per//2)),"black"); d=ImageDraw.Draw(sh)
    for k,(n,t,cs) in enumerate(rows[s:s+per]):
        x0,y=(k%2)*(W*5+10),k//2*H
        for j,c in enumerate(cs[:5]):
            if T.get(c[0]): sh.paste(T[c[0]],(x0+j*W,y))
        d.text((x0+2,y+101),f"{n}: {t[:135]}".encode("latin-1","ignore").decode("latin-1"),fill="yellow")
    sh.save(f"fotos/cand-{s//per+1:02d}.jpg",quality=78)
print(len(rows))
