"""lento.py PLAN [n=m...]: cada escena, un solo gesto lento que dura lo que su frase (sin repetirse ni congelarse). Deja NNN.mp4 en clips/PLAN/fin y publica."""
import sys,json,subprocess,re,os,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
plan=sys.argv[1]; sus=dict(a.split('=') for a in sys.argv[2:]); G=Path('/home/claude/auto-youtube/guiones'); C=Path('/home/claude/clips')/plan; D=C/'fin'; D.mkdir(exist_ok=True)
g=json.load(open(G/f'{plan}.json')); mapa=[int(sus.get(str(m[0]),m[0])) for m in json.load(open(f'/home/claude/borr/{plan}.mapa'))]
P={'':.35,'short':.7,'long':1.3}; T=[(len(t.split())*.40+P[p]) for c in g['chapters'] for t,p in zip(c['paragraphs'],c['pauses'])]
runs=[]
for m,t in zip(mapa,T):
    if runs and runs[-1][0]==m: runs[-1][1]+=t
    else: runs.append([m,t])
dur={}
for m,t in runs: dur[m]=max(dur.get(m,0),t)
R={}
for l in open('/home/claude/suavizados.txt'):
    p,n,*r=l.split()
    if p==plan: R[int(n)]=r
def rango(n):
    r=R.get(n)
    if not r: return 0,9
    if r[0]!='quitar': return 0,int(r[0])-1
    a,b=map(int,r[1].split('-'))
    return (b+1,b+12) if a==0 else (0,min(a-1,13))
def hacer(n):
    a,b=rango(n); k=b-a+1; d=min(max(dur[n]*1.0,5.0),26); f=D/f'{n:03d}.mp4'; meta=D/f'{n:03d}.txt'; clave=f'{a}-{b} {d:.1f} '+subprocess.run(['md5sum',C/f'{n:03d}-crudo.mp4'],capture_output=True,text=True).stdout[:32]
    if f.exists() and meta.exists() and meta.read_text()==clave: return
    v=(f"select='between(n,{a},{b})',setpts=N/24/TB,setpts={d*24/max(k-1,1):.3f}*PTS,minterpolate=fps=15:mi_mode=mci:mc_mode=aobmc:vsbmc=1,tpad=stop_mode=clone:stop_duration=3,"
       "scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,unsharp=5:5:0.4,fps=30")
    r=subprocess.run(['ffmpeg','-v','error','-y','-i',C/f'{n:03d}-crudo.mp4','-vf',v,'-t',f'{d:.2f}','-an','-c:v','libx264','-crf','19','-preset','veryfast','-pix_fmt','yuv420p',f],capture_output=True,text=True)
    if r.returncode: print('MAL',n,r.stderr[-300:])
    else: meta.write_text(clave)
falta=[n for n in dur if not (C/f'{n:03d}-crudo.mp4').exists()]
if falta: sys.exit(f'faltan clips {falta}')
with ThreadPoolExecutor(2) as x: list(x.map(hacer,dur))
i=0
for c in g['chapters']:
    k=len(c['paragraphs']); c['clips']=[[f'd:clips-{plan}/{m:03d}.mp4'] for m in mapa[i:i+k]]; i+=k
g['cover']=f'd:dibujos-{plan}/portada.png'; (G/f'{plan}.json').write_text(json.dumps(g,ensure_ascii=False,indent=1)+'\n')
S='/tmp/claude-0/pub-'+plan; os.makedirs(S,exist_ok=True)
if not Path(S,'.git').exists(): subprocess.run(['git','init','-q','-b',f'clips-{plan}'],cwd=S,check=True)
for n in dur: shutil.copy(D/f'{n:03d}.mp4',S)
subprocess.run('git add -A . && git -c user.name=Claude -c user.email=noreply@anthropic.com commit -qm "clips revisados"; git push -q -f https://github.com/CarlosGomezS/auto-youtube clips-'+plan,shell=True,cwd=S,check=True,stderr=subprocess.DEVNULL)
print('listo',plan,len(dur),'clips; duración aprox',round(sum(T)/60,1),'min; escena más larga',round(max(dur.values()),1),'s; tamaño',sum(f.stat().st_size for f in D.glob('*.mp4'))>>20,'MB')
