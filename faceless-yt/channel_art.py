#!/usr/bin/env python3
"""Channel avatar (800x800) and banner (2560x1440, text inside the 1546x423 safe area)."""
import make_video as mv
from PIL import Image, ImageDraw

NAME, SLOGAN = "火柴人理财课", "每周 3 分钟，用火柴人讲明白钱的事"

# avatar
p = mv.Paint(seed=7)
p.d.rectangle([0, 0, mv.W, mv.H], fill=mv.YELLOW)
p.stick(900, 1350, "up", "smile", 2.4)
p.coin(1290, 330, 105)
av = p.img.crop((960 - 540, 0, 960 + 540, 1080)).resize((800, 800))
av.save("channel/avatar.png")

# banner
p = mv.Paint(seed=11)
img = Image.new("RGB", (2560, 1440), mv.YELLOW)
p.img, p.d = img, ImageDraw.Draw(img)
p.stick(760, 900, "point", "smile", 0.7)
p.text(NAME, 1340, 660, 150)
p.text(SLOGAN, 1360, 800, 60, mv.RED)
p.coins(1900, 870, 3)
p.coins(2000, 870, 5)
img.save("channel/banner.png")
print("ok")
