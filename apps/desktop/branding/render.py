"""Render the checked-in UniDesk Windows resources using sharp and Pillow."""
from io import BytesIO
from pathlib import Path
import struct
import subprocess

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
WINDOWS_FONTS = Path("C:/Windows/Fonts")


def render(name, size):
    result = subprocess.run(
        ["node", "-e", "require('sharp')(process.argv[1], {density: 144})"
         ".resize(Number(process.argv[2])).png().pipe(process.stdout)", str(ROOT / name), str(size)],
        check=True, capture_output=True,
    )
    return Image.open(BytesIO(result.stdout)).convert("RGBA")


def output_icons():
    master = render("icon.svg", 512)
    sizes = (16, 24, 32, 48, 64, 128, 256)
    for size in (256, 512):
        master.resize((size, size), Image.Resampling.LANCZOS).save(ROOT / f"icon-{size}.png")
    # Store every frame as PNG, including the full-resolution 256 px frame.
    offset = 6 + 16 * len(sizes)
    directory, frames = [], []
    for size in sizes:
        buffer = BytesIO()
        master.resize((size, size), Image.Resampling.LANCZOS).save(buffer, format="PNG")
        frame = buffer.getvalue()
        directory.append(struct.pack("<4B2H2I", size % 256, size % 256, 0, 0, 1, 32, len(frame), offset))
        frames.append(frame)
        offset += len(frame)
    (ROOT / "icon.ico").write_bytes(struct.pack("<3H", 0, 1, len(sizes)) + b"".join(directory + frames))


def output_wizard():
    scale = 3
    sidebar = Image.new("RGB", (164 * scale, 314 * scale))
    draw = ImageDraw.Draw(sidebar)
    for y in range(sidebar.height):
        t = y / (sidebar.height - 1)
        color = tuple(round(a + (b - a) * t) for a, b in zip((25, 22, 75), (53, 33, 141)))
        draw.line((0, y, sidebar.width, y), fill=color)

    def line(points, color, width=1):
        draw.line([(x * scale, y * scale) for x, y in points], fill=color, width=width * scale, joint="curve")

    def caption(y, value, size, color="#FFFFFF", bold=False, x=82, anchor="mt"):
        font = ImageFont.truetype(WINDOWS_FONTS / ("segoeuib.ttf" if bold else "segoeui.ttf"), size * scale)
        draw.text((x * scale, y * scale), value, fill=color, font=font, anchor=anchor)

    outline = "#6753AD"
    line(((19, 208), (84, 178), (149, 208), (19, 208)), outline, 2)
    line(((33, 203), (84, 185), (135, 203)), outline)
    line(((25, 214), (143, 214)), outline)
    for x in (36, 58, 80, 102, 124):
        line(((x, 218), (x, 249), (x + 7, 249), (x + 7, 218), (x, 218)), outline)
    line(((24, 254), (143, 254)), outline, 2)
    line(((15, 260), (153, 260)), outline)
    mark = render("mark-white.svg", 88 * scale)
    sidebar.paste(mark, (38 * scale, 27 * scale), mark)
    caption(113, "UniDesk", 31, bold=True)
    caption(150, "Campus Support Desk", 11, "#E4DFFF")
    caption(271, "Разработчики:", 9, "#DCD5FF", x=14, anchor="lt")
    caption(284, "Taissiya Khurdyukova", 10, x=14, anchor="lt")
    caption(298, "Danil Chernykhov", 10, x=14, anchor="lt")
    sidebar.resize((164, 314), Image.Resampling.LANCZOS).save(ROOT / "wizard-sidebar.bmp")

    header = Image.new("RGB", (150, 57), "white")
    icon = render("icon.svg", 38)
    header.paste(icon, (103, 9), icon)
    header.save(ROOT / "wizard-header.bmp")


if __name__ == "__main__":
    output_icons()
    output_wizard()
