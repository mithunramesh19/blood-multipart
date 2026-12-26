"""Render the review diagrams with Pillow and the DejaVu Sans fonts."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
ink, mint, amber = '#12253b', '#55e1ca', '#ffbf75'


def render(number, title, first, second, third, finding, limit):
    image = Image.new('RGB', (1600, 560), ink)
    draw = ImageDraw.Draw(image)

    def label(x, y, text, size, color='white', bold=False, width=1480, anchor='lm'):
        font = ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf', size)
        if draw.textlength(text, font=font) > width:
            raise ValueError(f'PR {number} overflows: {text}')
        draw.text((x, y), text, font=font, fill=color, anchor=anchor)

    label(60, 54, f'BLOOD   /   MULTIPART                                           EXPERIMENT   {number:0>2}', 25, mint, True)
    label(60, 129, title, 54, bold=True)
    for i, step in enumerate((first, second, third)):
        x = 60 + i * 520
        draw.rounded_rectangle((x, 201, x+440, 315), 18, mint if i == 2 else '#243f5b')
        label(x+220, 258, step, 34, ink if i == 2 else 'white', True, 419, 'mm')
        if i:
            label(x-40, 252, '→', 52, mint, anchor='mm')
    for y, key, value, accent in [(398, 'OBSERVED', finding, mint), (482, 'LIMIT', limit, amber)]:
        label(60, y, key, 24, accent, True)
        label(249, y, value, 32, width=1320)
    image.save(ROOT / f'{number}.png')


if __name__ == '__main__':
    for row in (ROOT / 'steps.txt').read_text().splitlines():
        render(*row.split('|'))
