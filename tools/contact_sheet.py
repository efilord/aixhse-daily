#!/usr/bin/env python3
"""Contact sheet of reel QA frames: python3 tools/contact_sheet.py <qa_dir> <out.jpg> [per_row]"""
import glob, os, sys
from PIL import Image

src, out = sys.argv[1], sys.argv[2]
per = int(sys.argv[3]) if len(sys.argv) > 3 else 4
files = sorted(glob.glob(os.path.join(src, '*.jpg')))
if not files:
    sys.exit('no frames in ' + src)
w, h = 360, 640
rows = (len(files) + per - 1) // per
sheet = Image.new('RGB', (per * w, rows * h), (0, 0, 0))
for i, f in enumerate(files):
    sheet.paste(Image.open(f).convert('RGB').resize((w, h)), ((i % per) * w, (i // per) * h))
sheet.save(out, quality=85)
print(out)
