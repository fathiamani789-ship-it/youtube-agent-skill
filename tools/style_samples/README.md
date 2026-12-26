# Style sample videos (ffmpeg)

`build_style_samples.py` turns four still images into 18 short style samples,
each with the Tamil narration and burned-in Tamil captions, plus a sidecar SRT.
It uses only ffmpeg (no Python dependencies besides the optional
`imageio-ffmpeg` wheel, which ships a static ffmpeg binary).

## Setup

```bash
pip install --break-system-packages imageio-ffmpeg   # or use a system ffmpeg
mkdir -p tools/style_samples/fonts
# Tamil caption font (Noto Sans Tamil, OFL):
cd /tmp && npm pack @expo-google-fonts/noto-sans-tamil && tar xzf expo-google-fonts-noto-sans-tamil-*.tgz
cp package/400Regular/NotoSansTamil_400Regular.ttf ~/youtube-agent-skill/tools/style_samples/fonts/NotoSansTamil-Regular.ttf
```

Put inputs in `tools/style_samples/src/`:

- `still_01.png` .. `still_04.png` (any size; cropped to 16:9)
- `narration.mp3` (about 13 s of Tamil narration)

The Latin labels use DejaVu fonts from `/usr/share/fonts/truetype/dejavu/`.

## Run

```bash
python3 tools/style_samples/build_style_samples.py            # all 18 styles
python3 tools/style_samples/build_style_samples.py --only comic_book sci_fi_hud
python3 tools/style_samples/build_style_samples.py --list
```

Outputs go to `tools/style_samples/out/` (git-ignored): one MP4 per style, plus
`captions.srt`. Each MP4 is 1920x1080 H.264 + AAC, 14 s (`vertical_reel` and
`quiz_short` are 1080x1920). Bitrate is capped at 10 Mbps.

## Styles

| Style | What it does |
|---|---|
| cinematic_trailer | 2.39:1 letterbox, teal-orange grade, vignette, title bar |
| depth_documentary | slow push-in, desaturated grade, film grain |
| scrapbook_collage | cut-out photo with white border, tilted, on paper |
| vertical_reel | 9:16, blurred full-bleed background, wrapped captions |
| quiz_short | 9:16 question card for 3.6 s, then captions |
| comic_book | posterised colour multiplied with ink edge lines |
| silent_film | sepia, 12 fps stutter, grain, centred intertitles, no sound |
| breaking_news | picture on top, red BREAKING strip, scrolling Tamil ticker |
| beat_montage | cuts every 0.48 s between the stills |
| kinetic_words | dimmed frame, large gold kinetic captions |
| watercolour_storybook | softened picture multiplied onto cream paper |
| edit_breakdown | split frame: original vs graded + grain, labelled |
| sci_fi_hud | dark frame, cyan edge overlay, scan line, HUD brackets |
| vhs_camcorder | oversaturated, noise, tracking bar, REC and timestamp |
| red_blue_poster | two-colour red/blue print |
| retro_pixel | low-resolution pixel look, posterised colour |
| terminal_hacker | green monochrome terminal, scanning line, status text |
| slideshow_crossfade | plain reference edit: stills, crossfades, narration, captions |

## Notes

- The ffmpeg build used here has no `posterize` filter, so posterising is done
  with `lutyuv` quantisation.
- Colons inside drawtext text must be escaped (`\:`).
- Captions come from the `CAPTIONS` list in the script (EP06 test narration).
  Change that list and the timings to match a real script.
