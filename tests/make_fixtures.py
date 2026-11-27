from pathlib import Path
from PIL import Image, ImageDraw

root = Path('/fixtures')
root.mkdir(exist_ok=True)
for index in range(12):
    width, height = 720, [480, 900, 650, 1080][index % 4]
    color = ['#a5bba3', '#cfa679', '#93adba', '#bfa9bc'][index % 4]
    photo = Image.new('RGB', (width, height), color)
    draw = ImageDraw.Draw(photo)
    draw.ellipse((120, 100, 600, 580), fill='#e7e3d1')
    draw.rectangle((0, height * 0.7, width, height), fill='#37554b')
    draw.text((35, 35), f'TEST IMAGE {index + 1:02}', fill='#25342e', font_size=36)
    photo.save(root / f'test-{index + 1:02}.jpg')
