# Mac setup — video stills (UNRWA, UNICEF, UNHCR, WFP: Gaza, Sudan, South Sudan, Yemen)

YouTube blocks cloud servers, so turning UN agency videos into reference stills runs on the owner's Mac.
`video_frames.py` scans recent uploads from UNRWA, UNICEF, UNHCR and WFP and keeps videos whose titles name Gaza,
Sudan, South Sudan or Yemen. Each still is tagged with its region.
Everything after frame extraction is the same pipeline as the nightly cloud run (`NIGHTLY.md`).

## One-time install

```bash
# Homebrew (skip if `brew -v` works)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install yt-dlp ffmpeg tesseract tesseract-lang git python

# the repo (any folder you like)
git clone https://github.com/carpindimes/Toys.git ~/GazaImageBank
cd ~/GazaImageBank && git checkout claude/relaxed-edison-y4afki
python3 -m venv .venv && source .venv/bin/activate
pip install "opencv-python-headless<5" pytesseract imagehash requests pillow numpy
```

## A run

```bash
cd ~/GazaImageBank/imagebank && source ../.venv/bin/activate
export IMAGEBANK_STATE=state/video IMAGEBANK_WORK=work_video IMAGEBANK_NAME_TAG=v
python3 video_frames.py --max-videos 6 --per-video 30   # new Gaza/Sudan/Yemen videos -> stills
python3 bank.py prep                                     # trim, 9:16 crop, OCR (catches burned-in subtitles), dedupe
```

Then review `work_video/batch_<n>.txt` exactly as in `NIGHTLY.md` step 4, and run `python3 bank.py finalize`.
Upload the images and contact sheet to the same Drive folders, then commit `imagebank/state/video`.
Video stills are named `<date>_<category>_v0001.jpg` (Gaza) or `<date>_<category>_sudan_v0001.jpg` / `_yemen_`,
so they never clash with photo names.

If this Claude session has no Google Drive connector, put the finished images from `work_video/out/<folder>/` into
`~/Documents/noor/gazaimages/ready/<folder>/` along with `work_video/contact_sheet_<date>.csv` (run `bank.py links`
with an empty `{}` file to produce it), and the owner drags them into Drive.

Notes:
- UNRWA videos often have burned-in subtitles and lower-third captions. OCR flags these and the visual review rejects
  them, or moves the 9:16 crop clear of the caption when possible.
- Video stills are credited to the agency (UNRWA, UNICEF, UNHCR or WFP) and are for internal reference only.

## Stills from any video (16:9 and 9:16)

```bash
cd ~/GazaImageBank/imagebank && source ../.venv/bin/activate   # wherever the repo is cloned
python3 stills.py ~/Downloads/cut/1201.mp4                      # -> ~/Downloads/cut/1201_stills/
```

Samples 2 frames a second, keeps the sharpest frame of each shot (up to 60, `--max` to change), trims black bars,
and saves every keeper as `16x9/…_16x9.jpg` and `9x16/…_9x16.jpg`, cropped around the faces or main subject, plus
the untouched frame in `full/` and a `contact_sheet.jpg` to look through. File names carry the time in the video
(`1201_00m42s_…`), so a still can be found again in the edit.
