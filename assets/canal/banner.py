from PIL import Image, ImageDraw, ImageFont
import math
S=3; W,H=2560,1440; F='assets/fonts/CrimsonText-SemiBold.ttf'
BG='#5A1A2A'; SOFT='#752F3F'; CREAM='#FDE8D0'; PEACH='#F79C72'
im=Image.new('RGB',(W*S,H*S),BG); d=ImageDraw.Draw(im)
def heart(cx,cy,r,c):
    pts=[]
    for i in range(400):
        t=2*math.pi*i/400
        pts.append(((cx+r*16*math.sin(t)**3/16)*S,(cy-r*(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))/16)*S))
    d.polygon(pts,fill=c)
def ring(cx,cy,r,w):
    b=[(cx-r)*S,(cy-r)*S,(cx+r)*S,(cy+r)*S]
    d.arc(b,0,360,fill=SOFT,width=w*S); d.arc(b,-90,200,fill=CREAM,width=w*S)
ring(255,720,205,26); heart(255,735,120,PEACH)
heart(2380,735,230,SOFT)
def line(t,size,y,c):
    f=ImageFont.truetype(F,size*S); w=d.textlength(t,font=f); assert w/S<1480,(t,w/S)
    d.text(((W*S-w)/2,y*S),t,font=f,fill=c)
line('Un Minuto para Sentir',158,545,CREAM)
line('Historias de familia, perdón y segundas oportunidades',62,738,PEACH)
line('Historias nuevas cada día, cortas y largas',46,830,CREAM)
im=im.resize((W,H),Image.LANCZOS); im.save('assets/canal/banner.png')
im.crop((507,508,2053,931)).save('/tmp/b_movil.png'); im.crop((0,508,2560,931)).save('/tmp/b_pc.png')
ic=Image.open('docs/icono-512.png').convert('RGBA'); print(ic.size)
m=Image.new('L',(600,600),0); ImageDraw.Draw(m).ellipse((0,0,599,599),fill=255)
ic=ic.resize((600,600),Image.LANCZOS); ic.putalpha(m); ic.resize((150,150),Image.LANCZOS).save('assets/canal/marca.png')
