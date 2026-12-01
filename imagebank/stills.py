#!/usr/bin/env python3
"""Pull the best stills from a video and save each as a 16:9 and a 9:16 image.

  python3 stills.py ~/Downloads/cut/1201.mp4             # -> ~/Downloads/cut/1201_stills/
  python3 stills.py clip.mp4 --out ~/Desktop/stills --max 40 --fps 2

Frames are sampled (default 2 per second) at full resolution and split into shots (cuts,
big changes in light or content, or every 12 s of a long take). The sharpest frame of each
shot is kept, near-duplicates are dropped, black bars are trimmed, and each keeper is
cropped to 16:9 and to 9:16 around the subject (faces first, else the most eye-catching area).

Output folder:
  16x9/  <name>_<mm>m<ss>s_16x9.jpg
  9x16/  <name>_<mm>m<ss>s_9x16.jpg
  full/  the untouched frame
  contact_sheet.jpg   every still side by side, for a quick look

Needs ffmpeg on PATH and the image bank's Python packages (see MAC_SETUP.md).
"""
import argparse, shutil, sys, tempfile
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bank import interest_point, trim_borders  # noqa: E402
from video_frames import extract  # noqa: E402


def crop_ratio(im, ratio, ix, iy):
    """Crop to width/height = ratio, keeping the subject at (ix, iy) (fractions) in frame."""
    w, h = im.size
    if w / h > ratio:  # too wide: slide a window left-right, subject centred
        cw = round(h * ratio)
        x = min(max(round(ix * w - cw / 2), 0), w - cw)
        return im.crop((x, 0, x + cw, h))
    ch = round(w / ratio)  # too tall: slide up-down, subject a little above centre (faces sit high)
    y = min(max(round(iy * h - ch * 0.4), 0), h - ch)
    return im.crop((0, y, w, y + ch))


def contact_sheet(pairs, dest, row_h=270):
    rows = []
    for name, wide, tall in pairs:
        a = wide.resize((round(row_h * 16 / 9), row_h))
        b = tall.resize((round(row_h * 9 / 16), row_h))
        row = Image.new("RGB", (a.width + b.width + 30, row_h + 22), "white")
        row.paste(a, (0, 22)); row.paste(b, (a.width + 30, 22))
        ImageDraw.Draw(row).text((4, 4), name, fill="black")
        rows.append(row)
    cols = 2
    rw = max(r.width for r in rows)
    sheet = Image.new("RGB", (rw * cols, rows[0].height * ((len(rows) + cols - 1) // cols)), "white")
    for i, r in enumerate(rows):
        sheet.paste(r, ((i % cols) * rw, (i // cols) * r.height))
    sheet.save(dest, quality=85)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("video")
    ap.add_argument("--out", help="output folder (default: <video name>_stills next to the video)")
    ap.add_argument("--max", type=int, default=60, help="most stills to keep (default 60)")
    ap.add_argument("--fps", type=float, default=2, help="frames sampled per second (default 2)")
    a = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found: brew install ffmpeg")
    video = Path(a.video).expanduser().resolve()
    if not video.exists():
        sys.exit(f"no such file: {video}")
    out = Path(a.out).expanduser() if a.out else video.with_name(video.stem + "_stills")
    for sub in ("16x9", "9x16", "full"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        frames = extract(video, Path(tmp), a.max, fps=a.fps, max_width=None)
        frames = sorted(frames)  # back into time order
        pairs = []
        for f in frames:
            secs = (int(f.stem.split("_")[1]) - 1) / a.fps
            name = f"{video.stem}_{int(secs // 60):02d}m{int(secs % 60):02d}s"
            im = Image.open(f).convert("RGB")
            im, _ = trim_borders(im)
            ix, iy, _faces = interest_point(im)
            wide, tall = crop_ratio(im, 16 / 9, ix, iy), crop_ratio(im, 9 / 16, ix, iy)
            im.save(out / "full" / f"{name}.jpg", quality=92)
            wide.save(out / "16x9" / f"{name}_16x9.jpg", quality=92)
            tall.save(out / "9x16" / f"{name}_9x16.jpg", quality=92)
            pairs.append((name, wide, tall))
    if not pairs:
        sys.exit("no usable frames found (video too dark, too short or all one shot?)")
    contact_sheet(pairs, out / "contact_sheet.jpg")
    w, h = Image.open(out / "full" / f"{pairs[0][0]}.jpg").size
    print(f"{len(pairs)} stills from {video.name} (frames {w}x{h}) -> {out}")
    print(f"  16:9 in {out / '16x9'}, 9:16 in {out / '9x16'}, contact sheet {out / 'contact_sheet.jpg'}")


if __name__ == "__main__":
    main()
