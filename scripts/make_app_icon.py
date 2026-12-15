"""Генерирует иконку приложения 512x512 для RuStore и Flet."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets/icon.png"
SIZE = 512
FONT = Path(r"C:\Windows\Fonts\arialbd.ttf")


def background() -> Image.Image:
    """Создаёт непрозрачный градиентный фон без прозрачных краёв."""
    image = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    top = (0, 128, 112)
    bottom = (0, 72, 61)
    for y in range(SIZE):
        ratio = y / (SIZE - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        draw.line((0, y, SIZE, y), fill=color)
    return image


def draw_mark(image: Image.Image) -> None:
    """Рисует белый знак «MG» по центру иконки."""
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT), 210)
    text = "MG"
    bbox = draw.textbbox((0, 0), text, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text(
        ((SIZE - width) / 2 - bbox[0], (SIZE - height) / 2 - bbox[1] - 10),
        text,
        font=font,
        fill="white",
    )
    draw.rounded_rectangle((156, 372, 356, 386), radius=7, fill="white")


def main() -> None:
    """Создаёт assets/icon.png, готовую к загрузке в RuStore."""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    image = background()
    draw_mark(image)
    image.save(OUTPUT, "PNG")
    print(f"Иконка создана: {OUTPUT} ({image.width}x{image.height})")


if __name__ == "__main__":
    main()
