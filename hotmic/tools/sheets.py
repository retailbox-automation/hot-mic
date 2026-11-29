"""Contact sheets of keyframes (file name = pts in 1/10 s) with a timestamp on each tile."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw

base = Path(sys.argv[1])  # .../work
for d in sorted((base / "kf").iterdir()):
    fr = sorted(d.glob("*.jpg"))
    cols = rows = 4
    for si in range(0, len(fr), cols * rows):
        chunk = fr[si:si + cols * rows]
        w, h = Image.open(chunk[0]).size
        sheet = Image.new("RGB", (cols * w, rows * h), "black")
        dr = ImageDraw.Draw(sheet)
        for i, p in enumerate(chunk):
            x, y = (i % cols) * w, (i // cols) * h
            sheet.paste(Image.open(p), (x, y))
            t = int(p.stem) / 10
            dr.rectangle([x, y, x + 70, y + 16], fill="black")
            dr.text((x + 4, y + 3), f"{int(t // 60)}:{t % 60:04.1f}", fill="yellow")
        out = base / "sheets" / f"{d.name}-{si // 16:02d}.jpg"
        sheet.save(out, quality=80)
        print(out.name, len(chunk))
