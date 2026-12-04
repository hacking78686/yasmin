"""Generates assets/avatar.png, icon.png, presplash.png (needs Pillow): python make_assets.py"""
from PIL import Image, ImageDraw, ImageFont


def grad(size, top, bot):
    im = Image.new('RGB', (size, size))
    d = ImageDraw.Draw(im)
    for y in range(size):
        t = y / size
        d.line([(0, y), (size, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return im


def logo(size, circle=True):
    bg = grad(size, (150, 70, 230), (240, 90, 170)).convert('RGBA')
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255) if circle else mask.paste(255, (0, 0, size, size))
    bg.putalpha(mask)
    d = ImageDraw.Draw(bg)
    try:
        f = ImageFont.load_default(size=int(size * 0.6))
    except TypeError:
        f = ImageFont.load_default()
    d.text((size / 2, size / 2), 'Y', fill='white', font=f, anchor='mm')
    return bg


logo(512).save('assets/avatar.png')
logo(512, False).save('assets/icon.png')
pre = grad(1024, (26, 10, 46), (115, 30, 115))
pre.paste(logo(360), (332, 332), logo(360))
pre.save('assets/presplash.png')
