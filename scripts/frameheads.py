import os
import sys
from PIL import Image
from pathlib import Path
sys.path.append(".")

from env_paths import AGS_SPRITE_PATH
from legend import NPC_HEADS

###############################################################################
## FRAME HEADS
##
## After executing ripviews.py --remap, iterate through the talking head views
## and apply a frame to them.
##
###############################################################################

def get_frame():
    path = os.path.join('..', 'rip', 'views', 'talkframe.bmp')
    if not os.path.isfile(path):
        print('invalid remap palette location: {}'.format(path))
        return None
    return Image.open(path)

def apply_frame(im_frame, im_head):
    if im_frame.size != im_head.size:
        print('aborting: {} != {}'.format(im_frame.size, im_head.size))
        return
        im_head.info["transparency"] = 0
    mask = im_head.point(lambda idx: 255 if idx != 0 else 0, mode='1')
    im_talky = im_frame.copy()
    im_talky.paste(im_head, (0, 0), mask)
    return im_talky

if __name__ == "__main__":
    folder = os.path.join('..', 'rip', 'views')
    im_frame = get_frame()

    for key, name in NPC_HEADS.items():
        folder = os.path.join('..', 'rip', 'views', "{}".format(key))
        for fname in os.listdir(folder):
            if fname.startswith('r'):
                ipath = os.path.join(folder, fname)
                opath = os.path.join(AGS_SPRITE_PATH, name, fname)
                Path(opath).parent.mkdir(exist_ok=True, parents=True)
                print("processing {}->{}".format(ipath, opath))
                im_head = Image.open(ipath)
                im_talky = apply_frame(im_frame, im_head)
                im_talky.save(opath)
