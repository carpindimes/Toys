#!/usr/bin/env python3
"""Turn UN agency YouTube videos (Gaza, Sudan, Yemen) into candidate stills for the image bank.

Runs on the owner's Mac (YouTube blocks cloud servers). Produces the same
work/candidates.json that bank.py writes, so the rest of the pipeline
(bank.py prep -> visual review -> bank.py finalize) is unchanged.

  export IMAGEBANK_STATE=state/video IMAGEBANK_WORK=work_video IMAGEBANK_NAME_TAG=v
  python3 video_frames.py [--max-videos 6] [--per-video 30]
  python3 bank.py prep
  ...review, finalize, upload as in NIGHTLY.md...

Needs: yt-dlp and ffmpeg on PATH (brew install yt-dlp ffmpeg).
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path

import cv2
import imagehash
from PIL import Image

ROOT = Path(__file__).resolve().parent
STATE_DIR = Path(os.environ.get("IMAGEBANK_STATE", ROOT / "state" / "video"))
WORK = Path(os.environ.get("IMAGEBANK_WORK", ROOT / "work_video"))
# (channel url, credit). A handle that has changed just prints a warning and is skipped.
CHANNELS = [("https://www.youtube.com/@UNRWA/videos", "UNRWA"), ("https://www.youtube.com/@UNRWA/shorts", "UNRWA"),
            ("https://www.youtube.com/@UNICEF/videos", "UNICEF"), ("https://www.youtube.com/@UNHCR/videos", "UNHCR"),
            ("https://www.youtube.com/@WorldFoodProgramme/videos", "WFP")]
REGIONS = {
    "gaza": re.compile(r"gaza|غزة|khan ?y[ou]nis|rafah|jabalia|deir al.?balah|nuseirat", re.I),
    "south-sudan": re.compile(r"south sudan|juba|malakal|bentiu|aweil|renk|jonglei|unity state", re.I),
    "sudan": re.compile(r"(?<!south )sudan|السودان|darfur|khartoum|el.?fasher|zamzam|tawila|kordofan|gezira|adr[eé]", re.I),
    "yemen": re.compile(r"yemen|اليمن|sana.?a\b|\baden\b|hodeidah|hudaydah|taiz|ma.?rib", re.I),
}


def region_of(title):
    for name, rx in REGIONS.items():
        if rx.search(title):
            return name
    return None


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw).stdout


def list_videos(limit):
    vids = []
    for ch, credit in CHANNELS:
        try:
            out = run(["yt-dlp", "--flat-playlist", "--playlist-end", str(limit),
                       "--print", "%(id)s\t%(title)s\t%(duration)s", ch])
        except subprocess.CalledProcessError as e:
            print(f"  ! could not list {ch}: {e.stderr[-300:]}", file=sys.stderr)
            continue
        for line in out.splitlines():
            vid, title, dur = (line.split("\t") + ["", ""])[:3]
            vids.append({"id": vid, "title": title, "duration": dur, "credit": credit})
    return vids


def extract(video, outdir, per_video, fps=1, max_width=1920):
    """`fps` frames per second -> split into shots -> keep the sharpest frame per shot
    (and per 12s of a long shot), then drop near-duplicates across the whole video."""
    outdir.mkdir(parents=True, exist_ok=True)
    vf = f"fps={fps}" + (f",scale='min({max_width},iw)':-2" if max_width else "")
    run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-vf", vf, "-q:v", "2", str(outdir / "s_%05d.jpg")])
    frames = sorted(outdir.glob("s_*.jpg"))
    info, prev_hist, prev_ph, prev_mean, shot, start = [], None, None, 0, 0, 0
    for i, f in enumerate(frames):
        im = cv2.imread(str(f))
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(cv2.resize(im, (160, 90)), cv2.COLOR_BGR2HSV)
        hist = cv2.normalize(cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256]), None).flatten()
        ph = imagehash.phash(Image.open(f))
        if prev_hist is not None and (cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL) < 0.7
                                      or ph - prev_ph > 18 or abs(g.mean() - prev_mean) > 20
                                      or i - start >= 12 * fps):
            shot += 1; start = i
        prev_hist, prev_ph, prev_mean = hist, ph, g.mean()
        usable = 25 < g.mean() < 235  # skip black/white title cards and fades
        info.append((shot, cv2.Laplacian(g, cv2.CV_64F).var() if usable else -1, f))
    best = {}
    for shot, sharp, f in info:
        if sharp > best.get(shot, (-1, None))[0]:
            best[shot] = (sharp, f)
    picks = sorted((v for v in best.values() if v[0] >= 60), key=lambda x: x[0], reverse=True)
    kept, hashes = [], []
    for sharp, f in picks:
        h = imagehash.phash(Image.open(f))
        if any(h - k <= 12 for k in hashes) or len(kept) >= per_video:
            continue
        hashes.append(h); kept.append(f)
    for f in frames:
        if f not in kept:
            f.unlink()
    return kept


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-videos", type=int, default=6)
    ap.add_argument("--per-video", type=int, default=30)
    ap.add_argument("--scan", type=int, default=60, help="recent uploads to look through per channel tab")
    a = ap.parse_args()
    for tool in ("yt-dlp", "ffmpeg"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found: brew install yt-dlp ffmpeg")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    seen_f = STATE_DIR / "videos_seen.json"
    seen = set(json.loads(seen_f.read_text())) if seen_f.exists() else set()
    if WORK.exists():
        shutil.rmtree(WORK)
    (WORK / "raw").mkdir(parents=True)
    todo = [dict(v, region=region_of(v["title"])) for v in list_videos(a.scan) if v["id"] not in seen]
    todo = [v for v in todo if v["region"]][:a.max_videos]
    print(f"{len(todo)} new Gaza/Sudan/Yemen videos to process")
    cands = []
    for v in todo:
        url = f"https://www.youtube.com/watch?v={v['id']}"
        mp4 = WORK / "videos" / f"{v['id']}.mp4"
        try:
            run(["yt-dlp", "-q", "-f", "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/b",
                 "--merge-output-format", "mp4", "-o", str(mp4), url])
            frames = extract(mp4, WORK / "frames" / v["id"], a.per_video)
        except subprocess.CalledProcessError as e:
            print(f"  ! {v['id']}: {(e.stderr or '')[-300:]}", file=sys.stderr)
            continue
        for f in frames:
            dest = WORK / "raw" / f"video_{v['id']}_{f.stem}.jpg"
            shutil.move(str(f), dest)
            w, h = Image.open(dest).size
            cands.append({"id": f"video:{v['id']}:{f.stem}", "source": f"{v['credit']} (YouTube video still)",
                          "download": url, "landing": url, "title": v["title"], "creator": v["credit"],
                          "license": f"{v['credit']} footage - internal reference only, credit {v['credit']}",
                          "region": v["region"],
                          "description": v["title"], "date": "", "orig_w": w, "orig_h": h,
                          "query": "unrwa video", "raw": str(dest)})
        mp4.unlink(missing_ok=True)
        seen.add(v["id"])
        print(f"  {v['id']} [{v['region']}]: {len(frames)} frames  ({v['title'][:70]})")
    (WORK / "candidates.json").write_text(json.dumps(cands, indent=1))
    seen_f.write_text(json.dumps(sorted(seen), indent=1))
    print(f"{len(cands)} candidate stills -> {WORK / 'candidates.json'}; next: python3 bank.py prep")


if __name__ == "__main__":
    main()
