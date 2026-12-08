"""Cut chunk renders (<cx>_<cy>.png, 2048 px) into 256 px WebP tiles: <out>/<z>/<x>_<y>.webp."""
import sys, os, glob
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
CHUNK, TILE = 2048, 256
def tiles(chunks, out, z, width, height):
    os.makedirs(f"{out}/{z}", exist_ok=True)
    n = size = 0
    for f in sorted(glob.glob(f"{chunks}/*.png")):
        cx, cy = map(int, os.path.basename(f)[:-4].split("_"))
        im = Image.open(f).convert("RGBA")
        for ty in range(CHUNK // TILE):
            for tx in range(CHUNK // TILE):
                x, y = cx * CHUNK + tx * TILE, cy * CHUNK + ty * TILE
                if x >= width or y >= height:
                    continue
                t = im.crop((tx * TILE, ty * TILE, tx * TILE + TILE, ty * TILE + TILE))
                if t.getextrema()[3][1] == 0:
                    continue  # fully transparent
                p = f"{out}/{z}/{x // TILE}_{y // TILE}.webp"
                opaque = t.getextrema()[3][0] == 255
                (t.convert("RGB") if opaque else t).save(p, "WEBP", quality=80, method=6)
                n += 1; size += os.path.getsize(p)
    print(f"zoom {z}: {n} tiles, {size / 1e6:.1f} MB")
if __name__ == "__main__":
    tiles(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]))
