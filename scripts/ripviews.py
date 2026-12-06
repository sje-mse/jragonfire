import os
import sys
import numpy as np
from PIL import Image
sys.path.append(".")

from riputils import *

LEN_RPAL = 72

###############################################################################
## RIP VIEWS
##
## Extract animated sprite information from .GRA files
## (previously unpacked from spk files using ripspk.py)
## and dump them to PNG, preparing for the possibility
## of exporting them to AGS.
##
## USAGE:
##
## python ripviews.py [--remap]
##
## if argument "--remap" is provided, makes an attempt to remap original color
## data to the sprite portion of the universal palette.
##
###############################################################################


# convert palette information from RGB555 to the flat 256 * 3 entry table
# expected by the PIL library.
def read_palette(f):
    palette = []
    for i in range(256):
        rgb555 = read_short(f)
        b = (0x1F & (rgb555 >> 0)) << 3
        g = (0x1F & (rgb555 >> 5)) << 3
        r = (0x1F & (rgb555 >> 10)) << 3
        palette.append(r)
        palette.append(g)
        palette.append(b)
    return palette

# raw pixel data
def read_mode_0(f, h, w):
    arr = []
    while (len(arr) < w * h):
        arr.append(read_byte(f))
    return arr

# pixel data interlaced with depth data.
def read_mode_1(f, h, w):
    dep = []
    arr = []
    while (len(arr) < w * h):
        arr.append(read_byte(f))
        dep.append(read_byte(f))
    return arr

# given the indexed image encoded in arr,
# return a PIL image.
# optionally, use the mapping provided in "pmap"
# to replace the indexes in "arr" with their mapped index in "rpal".
def create_img(w, h, arr, palette, rpal, pmap):
    img = Image.new('P', (w, h))
    if pmap:
        img.putpalette(rpal, 'RGB')
    else:
        img.putpalette(palette, 'RGB')

    for x in range(w):
        for y in range(h):
            index = (y * w) + x
            if index >= len(arr):
                print("invalid index attempted: {} >= {}".format(index, len(arr)))
                return img
            if pmap:
                pixel = pmap[arr[index]]
            else:
                pixel = arr[index]
            img.putpixel((x, y), pixel)
    return img

def read_collection(f, collection_offset, palette, mode, pmap):
    f.seek(collection_offset, 0)
    x = read_int(f)
    y = read_int(f)
    w = read_int(f)
    h = read_int(f)
    n = read_int(f)
    delay = read_int(f)
    flags = read_int(f)

    print("...{} {}x{} frames detected with delay {}".format(n, w, h, delay))
    if (n > 256 or w == 0 or h == 0 or n == 0):
        print("...corruption suspected. aborting.")
        return []

    # offsets
    frame_offsets = [read_int(f) for _ in range(n)]

    frames = list()
    for frame_num, frame_offset in enumerate(frame_offsets):
        f.seek(collection_offset + frame_offset, 0)
        if mode == 0:
            arr = read_mode_0(f, h, w)
        elif mode == 1:
            arr = read_mode_1(f, h, w)
        elif mode <= 4:
            arr = read_rle(f, h)
        else:
            print("unknown mode {} detected, corruption suspected. aborting.".format(mode))
            return frames
        frames.append(create_img(w, h, arr, palette, rpal, pmap))
    
    return frames

def process_file(filename, rpal):
    outdir = os.path.join('..', 'rip', 'views', os.path.basename(filename).split('.')[0])
    if not os.path.isdir(outdir):
        os.mkdir(outdir)

    with open(filename, "rb") as f:
        mode = read_int(f)
        num_collections = read_int(f)
        print("{}: {} collections encoded with mode {}".format(filename, num_collections, mode))
        palette = read_palette(f)
        pmap = get_pmap(palette, rpal)

        # offsets
        collection_offsets = [read_int(f) for _ in range(num_collections)]

        for c, offset in enumerate(collection_offsets):
            imgs = read_collection(f, offset, palette, mode, pmap)
            i = 0
            for img in imgs:
                if rpal:
                    outpath = os.path.join(outdir, "r{}v{}.png".format(c, i))
                else:
                    outpath = os.path.join(outdir, "{}v{}.png".format(c, i))
                img.save(outpath)
                i += 1

def get_rpal():
    path = os.path.join('..', 'rip', 'views', '999.bmp')
    if not os.path.isfile(path):
        print('invalid remap palette location: {}'.format(path))
        return []
    rpal = Image.open(path).getpalette()
    for i in range(LEN_RPAL * 3, len(rpal)):
        rpal[i] = 0
    return rpal


def to_linear(c):
    return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92

def pixel_rgb_to_oklab(r, g, b):
    # Convert sRGB to linear RGB

    r = to_linear(r / 255)
    g = to_linear(g / 255)
    b = to_linear(b / 255)

    # Convert linear RGB to Oklab
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b

    l = np.cbrt(l)
    m = np.cbrt(m)
    s = np.cbrt(s)

    L = l * 0.2104542553 + m * 0.7936177850 - s * 0.0040720468
    a = l * 1.9779984951 - m * 2.4285922050 + s * 0.4505937099
    b = l * 0.0259040371 + m * 0.7827717662 - s * 0.8086757660

    return L, a, b

def palette_rgb_to_oklab(palette, length):
    result = []
    for i in range(length):
        result.append(pixel_rgb_to_oklab(palette[i*3], palette[i*3+1], palette[i*3+2]))
    return result

# attempt to create a mapping from indexes from the extracted palette "pal"
# to the sprite palette "rpal". Uses a fairly naive algorithm.
def get_pmap(pal, rpal):
    if not rpal:
        return dict()

    pmap = dict()
    p_lab = palette_rgb_to_oklab(pal, 256)
    r_lab = palette_rgb_to_oklab(rpal, LEN_RPAL)

    for i in range(256):
        p_r, p_g, p_b = p_lab[i]
        best = 3.
        best_index = 0
        for j in range(LEN_RPAL):
            r_r, r_g, r_b = r_lab[j]
            dist = (p_r - r_r) ** 2 + (p_g - r_g) ** 2 + (p_b - r_b) ** 2
            if dist < best:
                best_index = j
                best = dist
        pmap[i] = best_index
    pmap[255] = 255
    return pmap

if __name__ == "__main__":
    rpal = []
    if "--remap" in sys.argv:
        rpal = get_rpal()

    '''
    folder = os.path.join('..', 'rip', 'CDN', 'GRA')
    for fname in os.listdir(folder):
        path = os.path.join(folder, fname)
        if os.path.isfile(path):
            process_file(path, rpal)
        else:
            print("404 {}".format(path))
    '''

    for headnum in range(1000):
        filename = "{}.GRA".format(100000 + headnum)
        path = os.path.join('..', 'rip', 'CDN', 'GRA', "{}.GRA".format(100000 + headnum))
        if os.path.isfile(path):
            process_file(path, rpal)
        else:
            print("404 {}".format(path))
