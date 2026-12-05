import json, sys
from PIL import Image, ImageDraw, ImageFont
G = json.load(open('/tmp/guiderects.json')); P = json.load(open('out/zones.json'))
W,H = 1080,1920; S = 0.36
f='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
font = ImageFont.truetype(f, 46); small = ImageFont.truetype(f, 30)
items=[('youtube','YouTube Shorts'),('tiktok','TikTok'),('instagram','Instagram Reels'),('youtube+tiktok+instagram','Multi-Platform (all 3)')]
panels=[]
for key,label in items:
    base = Image.new('RGBA',(W,H)); d0=ImageDraw.Draw(base)
    for y in range(0,H,8): d0.rectangle([0,y,W,y+8], fill=(60+y//40,70+y//60,95,255))
    for level,col,op in [('caution',(255,217,0),.30),('blocked',(235,51,46),.45)]:
        ov = Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(ov)
        for r in G[key][level]: d.rectangle([r['x1'],r['y1'],r['x2']-1,r['y2']-1], fill=col+(int(255*op),))
        base = Image.alpha_composite(base, ov)
    d=ImageDraw.Draw(base)
    d.text((W/2,H/2-30), label, font=font, fill='white', anchor='mm')
    panels.append(base.resize((int(W*S),int(H*S))))
pad=26; leg=110
out = Image.new('RGB',(len(panels)*panels[0].width+pad*(len(panels)+1), panels[0].height+pad*2+leg),(24,24,28))
for i,p in enumerate(panels): out.paste(p,(pad+i*(p.width+pad),pad))
d=ImageDraw.Draw(out); y=panels[0].height+pad+30
d.rectangle([pad,y,pad+36,y+36],fill=(235,51,46)); d.text((pad+50,y+18),'BLOCKED: app UI covers this on normal posts (from your guides)',font=small,fill='white',anchor='lm')
d.rectangle([pad,y+50,pad+36,y+86],fill=(255,217,0)); d.text((pad+50,y+68),'CAUTION: covered on ads / long captions (platforms\' published safe zones)',font=small,fill='white',anchor='lm')
out.save(sys.argv[1]); print(out.size)
