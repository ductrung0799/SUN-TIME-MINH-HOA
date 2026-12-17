"""Generate a deterministic scenic lake-and-mountain background using Pillow."""
from __future__ import annotations
import argparse, random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", default="landscape_base.jpg")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    a = p.parse_args()
    w, h = a.width, a.height
    if w < 800 or h < 450 or w > 10000 or h > 10000:
        raise SystemExit("Image dimensions must be between 800x450 and 10000x10000.")
    random.seed(57)
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    top, horizon, lower = (29,52,79), (239,166,123), (246,196,143)
    for y in range(h):
        t = y / max(1, int(h*.66))
        c = lerp(top,horizon,min(1,t)) if t<=1 else lerp(horizon,(131,151,150),min(1,(t-1)/.34))
        if .55<t<1: c=lerp(c,lower,max(0,1-abs(t-.83)/.2)*.18)
        d.line((0,y,w,y),fill=c)
    glow=Image.new("RGBA",(w,h),(0,0,0,0)); gd=ImageDraw.Draw(glow)
    sx,sy=int(w*.73),int(h*.405)
    for r,alpha in [(int(w*.19),18),(int(w*.12),24),(int(w*.07),34),(int(w*.035),55)]:
        gd.ellipse((sx-r,sy-r,sx+r,sy+r),fill=(255,190,130,alpha))
    im=Image.alpha_composite(im.convert("RGBA"),glow.filter(ImageFilter.GaussianBlur(int(w*.025))))
    d=ImageDraw.Draw(im); sr=int(w*.021)
    d.ellipse((sx-sr,sy-sr,sx+sr,sy+sr),fill=(255,223,176,238))
    clouds=Image.new("RGBA",(w,h),(0,0,0,0)); cd=ImageDraw.Draw(clouds)
    for _ in range(16):
        x=random.randint(-int(w*.1),int(w*1.03)); y=random.randint(int(h*.18),int(h*.48))
        ww=random.randint(int(w*.07),int(w*.24)); hh=random.randint(int(h*.008),int(h*.025))
        cd.ellipse((x,y,x+ww,y+hh),fill=(255,219,192,random.randint(12,30)))
    im=Image.alpha_composite(im,clouds.filter(ImageFilter.GaussianBlur(int(w*.008))))
    d=ImageDraw.Draw(im)
    ridges=[
      ([(0,.60),(.08,.52),(.16,.57),(.28,.43),(.37,.55),(.48,.47),(.61,.58),(.75,.48),(.87,.56),(1,.49),(1,.76),(0,.76)],(91,111,128,205)),
      ([(0,.67),(.13,.59),(.25,.65),(.39,.54),(.50,.65),(.64,.55),(.78,.66),(.91,.57),(1,.64),(1,.83),(0,.83)],(58,90,103,235)),
      ([(0,.73),(.10,.66),(.22,.72),(.35,.62),(.47,.72),(.60,.64),(.74,.73),(.88,.63),(1,.70),(1,.88),(0,.88)],(31,70,76,255))
    ]
    for pts,col in ridges: d.polygon([(int(x*w),int(y*h)) for x,y in pts],fill=col)
    wt=int(h*.70)
    for y in range(wt,h):
        c=lerp((103,131,132),(15,43,51),(y-wt)/(h-wt))
        d.line((0,y,w,y),fill=(*c,255))
    for _ in range(360):
        y=random.randint(wt+4,h-8); x=random.randint(0,w-1); ln=random.randint(max(2,int(w*.004)),max(3,int(w*.07)))
        col=(255,random.randint(165,205),random.randint(125,165),random.randint(8,42)) if abs(x-sx)<w*.15 else (181,205,197,random.randint(8,42))
        d.line((x,y,min(w,x+ln),y),fill=col,width=random.choice([1,2,3]))
    d.polygon([(0,int(h*.69)),(int(w*.18),int(h*.74)),(int(w*.31),h),(0,h)],fill=(16,49,48,255))
    d.polygon([(w,int(h*.69)),(int(w*.83),int(h*.73)),(int(w*.68),h),(w,h)],fill=(13,44,44,255))
    for side in (0,1):
        for _ in range(42):
            x=random.randint(-int(w*.02),int(w*.22)); x=w-x if side else x
            y=random.randint(int(h*.52),int(h*.88)); r=random.randint(int(w*.006),int(w*.024))
            col=random.choice([(13,42,42,255),(18,56,52,255),(23,64,57,255),(28,72,61,255)])
            d.ellipse((x-r,y-r,x+r,y+r),fill=col)
        for _ in range(9):
            x=random.randint(0,int(w*.20)) if not side else random.randint(int(w*.80),w)
            ground=random.randint(int(h*.82),h); th=random.randint(int(h*.18),int(h*.42))
            trunk=max(3,int(w*.002)); d.rectangle((x-trunk,ground-th*.25,x+trunk,ground),fill=(11,37,38,255))
            for j in range(4):
                yy=ground-th+j*th*.20; spread=th*(.19-j*.025)
                d.polygon([(x,yy-th*.10),(x-spread,yy+th*.25),(x+spread,yy+th*.25)],fill=(12+j,43+j*2,42+j,255))
    for _ in range(min(2800,max(700,w*h//3000))):
        x=random.randint(0,w-1); y=random.randint(int(h*.82),h-1); length=random.randint(5,max(6,int(h*.065)))
        col=random.choice([(8,32,34,220),(20,55,45,210),(37,77,54,190),(95,111,70,150)])
        d.line((x,y,x+random.randint(-8,8),y-length),fill=col,width=random.choice([1,2,3]))
    out=Image.blend(im.convert("RGB"),Image.effect_noise((w,h),90).convert("RGB"),.025)
    out=ImageEnhance.Color(out).enhance(1.05)
    out.save(Path(a.output),"JPEG",quality=90,optimize=True,progressive=True)
    print(f"Generated {a.output} ({w}x{h})")

if __name__=="__main__":
    main()
