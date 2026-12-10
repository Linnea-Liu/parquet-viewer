"""生成应用图标 assets/icon.ico 与 assets/icon.png（需要 Pillow）。"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def draw(size: int = 256) -> Image.Image:
    s = size / 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8 * s, 8 * s, 248 * s, 248 * s], radius=44 * s, fill=(37, 99, 235, 255))
    # 表格
    d.rounded_rectangle([40 * s, 48 * s, 216 * s, 132 * s], radius=10 * s, fill=(255, 255, 255, 255))
    d.rectangle([40 * s, 48 * s, 216 * s, 72 * s], fill=(191, 219, 254, 255))
    for x in (98, 156):
        d.line([x * s, 48 * s, x * s, 132 * s], fill=(37, 99, 235, 255), width=max(1, int(4 * s)))
    for y in (72, 102):
        d.line([40 * s, y * s, 216 * s, y * s], fill=(37, 99, 235, 255), width=max(1, int(4 * s)))
    # 柱状图
    for x0, h, color in ((48, 50, (253, 224, 71)), (98, 80, (134, 239, 172)), (148, 64, (252, 165, 165)), (190, 96, (255, 255, 255))):
        d.rounded_rectangle([x0 * s, (216 - h) * s, (x0 + 30) * s, 216 * s], radius=5 * s, fill=color + (255,))
    return img


def main() -> None:
    out_dir = os.path.join(ROOT, "assets")
    os.makedirs(out_dir, exist_ok=True)
    img = draw(256)
    img.save(os.path.join(out_dir, "icon.png"))
    img.save(os.path.join(out_dir, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("已生成 assets/icon.ico 与 assets/icon.png")


if __name__ == "__main__":
    main()
