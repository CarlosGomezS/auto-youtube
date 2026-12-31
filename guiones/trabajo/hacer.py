"""hacer.py X.txt -> guiones + plan. Frases sueltas; tras ellas '> quien | dibujo | movimiento' (escena que las cubre). {x} = alias."""
import sys,re,json,subprocess
from pathlib import Path
R=Path('/home/claude/auto-youtube'); p=Path(sys.argv[1]); t=p.read_text()
head,cast,body=re.split(r'^---\s*$',t,maxsplit=2,flags=re.M)
P={};M={};A={}; port=None
for l in cast.strip().splitlines():
    f=[x.strip() for x in l.split('|')]
    if f[0]=='portada': port=f[1:]; continue
    if l.strip(): n,m,a,d=f; P[n]=d; M[n]=m; A[n]=a
largo=any(l.startswith('#') for l in body.splitlines())
def sub(s): return re.sub(r'\{(\w+)\}',lambda m:A[m[1]],s)
END=' Close-up, chest up, closed mouths, no hands visible.'
def up(s): return s[0].upper()+s[1:]
esc=[];mapa=[];n=0;out=[];pend=[]
Q={'julian':'old man portrait','carmen':'old woman portrait','lucia':'young woman portrait'}
for l in body.strip().splitlines():
    l=l.strip()
    if not l: continue
    if l.startswith('#'): out.append(l); continue
    if l.startswith('>'):
        q,d,m=[x.strip() for x in l[1:].split('|')]; q=q.split()
        for x in q: assert x in P,(x,l)
        esc.append({'quien':q,'dibujo':up(sub(d))+('' if 'NOEND' in d else END),'movimiento':(up(sub(m))+' Lips stay pressed together all the time, only the eyes and eyebrows move slightly.') if 'eyes closed' not in d.lower() else 'They sleep peacefully or hug with their eyes gently closed. The eyes stay closed from beginning to end, eyelids down, lips pressed together, only slow deep breathing.','hasta':n}); k=len(esc)
        if pend: mapa+=[[k] for _ in pend]
        else: mapa[-1].append(k)
        for s,pa in pend: out.append(f"{s}|{Q[M[q[0]]] if q else 'house window light'}|{pa}")
        pend=[]; continue
    m=re.search(r' /([sl])$',l); pa=m[1] if m else ''; pend.append((l[:-3] if m else l,pa)); n+=1
assert not pend,pend
if any(len(m)>1 for m in mapa):
    [e.pop('hasta') for e in esc]
json.dump(mapa,open(p.with_suffix('.mapa'),'w'))
for e in esc: e['dibujo']=e['dibujo'].replace('NOEND','')
tmp=Path('/tmp/claude-0/b')/p.name; tmp.parent.mkdir(exist_ok=True); tmp.write_text(head.strip()+'\n---\n'+'\n'.join(out))
plan={'nombre':p.stem,'formato':'horizontal' if largo else 'vertical','personajes':P,'modelo':M,'portada':{'quien':port[0].split(),'dibujo':up(sub(port[1]))},'escenas':esc}
(R/f'guiones/animacion/{p.stem}.json').write_text(json.dumps(plan,ensure_ascii=False,indent=1)+'\n')
print(len(esc),'escenas',n,'frases')
r=subprocess.run(['python','-m','src.workshop','montar',str(tmp)],cwd=R,capture_output=True,text=True);print(r.stdout,r.stderr[-800:])
sys.path.insert(0,str(R)); from src.animation import problems; print(problems(plan) or 'plan bien')
