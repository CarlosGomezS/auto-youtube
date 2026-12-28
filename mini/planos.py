import io,json,os,time,urllib.request
from PIL import Image,ImageDraw
K=os.environ["PIXABAY_API_KEY"]; ids=json.load(open("mini/planos.json")); seen={}
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read()
for c in dict.fromkeys(ids):
    kind,n=c.split("-")[1][0],c.split("-")[1][1:]
    try:
        h=json.loads(get(f"https://pixabay.com/api/{'videos/' if kind=='v' else ''}?key={K}&id={n}"))["hits"][0]
        im=Image.open(io.BytesIO(get(h["videos"]["tiny"]["thumbnail"] if kind=="v" else h["webformatURL"]))).convert("RGB"); im.thumbnail((200,112)); seen[c]=im
    except Exception as x: print(c,type(x).__name__)
    time.sleep(.65)
W,H,C,R=200,126,8,12
for s in range(0,len(ids),C*R):
    sheet=Image.new("RGB",(W*C,H*R),"black"); d=ImageDraw.Draw(sheet)
    for k,c in enumerate(ids[s:s+C*R]):
        x,y=k%C*W,k//C*H
        if c in seen: sheet.paste(seen[c],(x,y))
        d.text((x+3,y+113),str(s+k+1),fill="white")
    sheet.save(f"fotos/planos-{s//(C*R)+1}.jpg",quality=80)
print(len(seen),"de",len(set(ids)))
