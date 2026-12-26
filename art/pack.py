"""Turn renders into web assets: python pack.py <frontend/public>"""
import os,sys
from PIL import Image,ImageEnhance,ImageFilter,ImageChops
out=sys.argv[1]
def grade(m,b=1.12,c=1.07,s=1.08):
    a=m.getchannel('A') if m.mode=='RGBA' else None;m=m.convert('RGB')
    glow=m.point(lambda v:max(0,v-170)*2).filter(ImageFilter.GaussianBlur(m.width//45));m=ImageChops.screen(m,glow.point(lambda v:int(v*.35)))
    m=ImageEnhance.Color(ImageEnhance.Contrast(ImageEnhance.Brightness(m).enhance(b)).enhance(c)).enhance(s)
    if a:m.putalpha(a)
    return m
for f in sorted(os.listdir('food')):
    m=Image.open('food/'+f);n=f[:-4]
    if n.endswith('_cut'):grade(m.convert('RGBA')).resize((640,512),Image.LANCZOS).save(f'{out}/food/{n[:-4]}-cut.webp',quality=86,method=6)
    else:grade(m.convert('RGB')).save(f'{out}/food/{n}.webp',quality=84,method=6)
p=grade(Image.open('palace.png').convert('RGB'),1.05,1.05,1.05);p.save(f'{out}/scene/palace.webp',quality=84,method=6);p.resize((1400,788)).save('p.jpg',quality=88)
