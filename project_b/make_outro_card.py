#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_outro_card.py —— 生成固定片尾卡：圆环文字 + 圈内鲸鱼娘 + 点赞关注 + QQ音乐 CTA

输出：E:\\wx\\论文素材_王晰作传\\剪映素材\\_build\\outro_card.png
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path(r"E:\wx\论文素材_王晰作传\剪映素材")
TMP = BASE / "_build"
BG = BASE / "竖屏_底图_1080x1920.png"
CHAR = TMP / "char_frames" / "001.png"
FB = r"C:\Windows\Fonts\msyhbd.ttc"
FR = r"C:\Windows\Fonts\msyh.ttc"
W, H = 1080, 1920


def ring_text(img: Image.Image, center, radius, text, font, fill, start_angle=-90):
    """把文字沿圆周排布（每个字旋转朝外）"""
    d = ImageDraw.Draw(img)
    n = len(text)
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        angle = start_angle + 360 * i / n
        rad = math.radians(angle)
        x = center[0] + radius * math.cos(rad)
        y = center[1] + radius * math.sin(rad)
        # 单字画在小图再旋转
        bbox = font.getbbox(ch)
        cw, chh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        glyph = Image.new("RGBA", (cw + 8, chh + 8), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glyph)
        gd.text((4 - bbox[0], 4 - bbox[1]), ch, font=font, fill=fill)
        glyph = glyph.rotate(-(angle + 90), expand=True, resample=Image.BICUBIC)
        img.alpha_composite(glyph, (int(x - glyph.width / 2), int(y - glyph.height / 2)))


def main():
    bg = Image.open(BG).convert("RGBA").filter(ImageFilter.GaussianBlur(26))
    overlay = Image.new("RGBA", (W, H), (8, 10, 16, 225))
    bg.alpha_composite(overlay)
    d = ImageDraw.Draw(bg)

    cx, cy, R = 540, 780, 300
    ring_font = ImageFont.truetype(FB, 30)

    # 外圈文字（两遍，铺满圆周）
    ring_text(bg, (cx, cy), R + 62,
              "一分钟听懂王晰的低音 · 一分钟听懂王晰的低音 · ",
              ring_font, (255, 209, 102, 235))

    # 圆环
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(255, 209, 102, 220), width=5)
    d.ellipse([cx - R - 10, cy - R - 10, cx + R + 10, cy + R + 10], outline=(255, 209, 102, 70), width=2)

    # 圈内鲸鱼娘（半身）
    char = Image.open(CHAR).convert("RGBA")
    # 裁上半身（头 + 肩）
    cw, chh = char.size
    bust = char.crop((0, 0, cw, int(chh * 0.78)))
    # 圆形遮罩
    mask = Image.new("L", bust.size, 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([0, 0, bust.width, bust.width], fill=255)
    # 缩放到直径 2R-30 内
    target = 2 * R - 40
    scale = target / bust.width
    bust = bust.resize((target, int(bust.height * scale)), Image.LANCZOS)
    mask = mask.resize(bust.size, Image.LANCZOS)
    bx = cx - bust.width // 2
    by = cy - bust.width // 2
    bg.paste(bust, (bx, by), mask)

    # 下方文字
    def center_text(y, text, font, fill):
        b = d.textbbox((0, 0), text, font=font)
        d.text(((W - (b[2] - b[0])) / 2, y), text, font=font, fill=fill)

    center_text(1230, "记得点赞 · 关注 · 收藏", ImageFont.truetype(FB, 42), (255, 255, 255, 240))
    center_text(1310, "鲸鱼娘音乐微鉴赏", ImageFont.truetype(FR, 28), (139, 150, 173, 235))

    # CTA 绿色药丸
    cta = "QQ音乐搜《多听有益》"
    cf = ImageFont.truetype(FB, 46)
    b = d.textbbox((0, 0), cta, font=cf)
    tw, th = b[2] - b[0], b[3] - b[1]
    pad_x, pad_y = 34, 18
    x0 = (W - tw) / 2 - pad_x
    y0 = 1390
    d.rounded_rectangle([x0, y0, x0 + tw + pad_x * 2, y0 + th + pad_y * 2], radius=44,
                        fill=(29, 185, 84, 245))
    d.text(((W - tw) / 2, y0 + pad_y - b[1]), cta, font=cf, fill=(255, 255, 255, 255))

    out = TMP / "outro_card.png"
    bg.convert("RGB").save(out)
    print("片尾卡 →", out)


if __name__ == "__main__":
    main()
