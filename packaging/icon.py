"""画图标 → packaging/icon.png（要 Pillow；改了样子才需要重跑）。"""
import os
from PIL import Image, ImageDraw
S = 1024 / 32 * 2
im = Image.new('RGBA', (2048, 2048), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
b = lambda x, y, w, h: [x * S, y * S, (x + w) * S, (y + h) * S]
d.rounded_rectangle(b(1.5, 1.5, 29, 29), 6.5 * S, '#1f3b57')
d.rectangle(b(9.2, 6, 1.6, 20), 'white'); d.rectangle(b(21.2, 8, 1.6, 18), 'white')
d.rectangle(b(7, 11, 6, 10), '#e8b04a'); d.ellipse(b(17, 12, 10, 10), 'white')
im.resize((1024, 1024), Image.LANCZOS).save(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icon.png'))
