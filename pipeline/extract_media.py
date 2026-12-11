"""从原课件 pptx 抽出图片（按页号命名），并为每章拼一张带编号的缩略图总览，供撰稿时挑图。"""
import io, sys, json, hashlib, pathlib
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from PIL import Image, ImageDraw, ImageFont
import chapters
OUT = chapters.P / 'biaozhun/source/media'
FONT = ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 18)

def pics(shapes):
    for s in shapes:
        if s.shape_type == MSO_SHAPE_TYPE.GROUP: yield from pics(s.shapes)
        elif s.shape_type == MSO_SHAPE_TYPE.PICTURE: yield s

for n, f in sorted(chapters.find('conv/pptx', '.pptx').items()):
    d = OUT / f'L{n:02d}'; d.mkdir(parents=True, exist_ok=True)
    seen, index = set(), []
    for pi, slide in enumerate(Presentation(f).slides, 1):
        for k, sh in enumerate(pics(slide.shapes)):
            try: blob = sh.image.blob
            except Exception: continue
            hsh = hashlib.md5(blob).hexdigest()
            if hsh in seen: continue
            seen.add(hsh)
            try: im = Image.open(io.BytesIO(blob)); im.load()
            except Exception: continue
            if min(im.size) < 160 or len(blob) < 15000: continue  # 图标、装饰
            im = im.convert('RGB'); im.thumbnail((1600, 1600))
            name = f'p{pi:02d}-{k}.jpg'; im.save(d / name, quality=85)
            index.append({'file': name, 'page': pi, 'size': im.size})
    (d / 'index.json').write_text(json.dumps(index, ensure_ascii=False))
    # 总览图：每格 240x180 + 文件名
    cols = 6; rows = (len(index) + cols - 1) // cols or 1
    sheet = Image.new('RGB', (cols * 250, rows * 215), 'white'); dr = ImageDraw.Draw(sheet)
    for i, it in enumerate(index):
        im = Image.open(d / it['file']); im.thumbnail((240, 180))
        x, y = (i % cols) * 250 + 5, (i // cols) * 215 + 5
        sheet.paste(im, (x, y)); dr.text((x, y + 184), it['file'], fill='black', font=FONT)
    sheet.save(OUT / f'L{n:02d}-contact.jpg', quality=80)
    print(n, len(index))
