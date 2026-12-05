# Prepares ChatGPT art for the game.
#   uv run --with pillow tools/prep_art.py tile  <in.png> <out.png>
#       cuts where the pattern repeats and blends the joint, so the image tiles without a seam
#   uv run --with pillow tools/prep_art.py split <sheet.png> <out_dir> name1 name2 ...
#       cuts a transparent sheet into its objects (left to right) and trims each
import sys
from PIL import Image, ImageChops, ImageStat

OVERLAP = 96  # pattern already lines up at the cut, so a wide blend only evens out brightness


def tile(src, dst):
    """Cut where the image repeats best (bricks/planks line up), then blend a thin strip."""
    im = Image.open(src).convert('RGB')
    w, h = im.size
    probe = im.crop((0, 0, 16, h))
    diff = lambda x: sum(ImageStat.Stat(ImageChops.difference(im.crop((x, 0, x + 16, h)), probe)).mean)
    cut_x = min(range(w // 2, w - OVERLAP), key=diff)  # leave room for the blend strip
    out = im.crop((0, 0, cut_x, h))
    for x in range(OVERLAP):
        col = Image.blend(im.crop((cut_x + x, 0, cut_x + x + 1, h)), im.crop((x, 0, x + 1, h)), x / OVERLAP)
        out.paste(col, (x, 0))
    out.save(dst)
    print('tile', out.size, 'cut at', cut_x, 'diff', round(diff(cut_x), 2))


def split(src, out_dir, names):
    im = Image.open(src).convert('RGBA')
    w, h = im.size
    alpha = im.getchannel('A').point(lambda v: 255 if v > 24 else 0)
    cols = [alpha.crop((x, 0, x + 1, h)).getbbox() is not None for x in range(w)]
    runs, start = [], None
    for x, filled in enumerate(cols + [False]):
        if filled and start is None:
            start = x
        if not filled and start is not None:
            if x - start > 20:  # ignore specks
                runs.append((start, x))
            start = None
    # merge runs split by thin gaps inside one object
    merged = []
    for r in runs:
        if merged and r[0] - merged[-1][1] < 4:
            merged[-1] = (merged[-1][0], r[1])
        else:
            merged.append(r)
    print('found', len(merged), 'objects', merged)
    assert len(merged) == len(names), f'expected {len(names)} objects, found {len(merged)}'
    for (x0, x1), name in zip(merged, names):
        part = im.crop((x0, 0, x1, h))
        part = part.crop(part.getchannel('A').point(lambda v: 255 if v > 24 else 0).getbbox())
        part.save(f'{out_dir}/{name}.png')
        print(name, part.size)


if __name__ == '__main__':
    cmd, *args = sys.argv[1:]
    tile(*args) if cmd == 'tile' else split(args[0], args[1], args[2:])
