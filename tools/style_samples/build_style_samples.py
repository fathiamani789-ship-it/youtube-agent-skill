#!/usr/bin/env python3
"""Build Tamil-channel style sample videos from still images, using ffmpeg only.

Each style is a small ffmpeg filter graph applied to a shared base edit
(4 stills with slow zoom and crossfades), with the Tamil narration and
burned-in Tamil captions. A sidecar SRT is written next to the videos.

Inputs (not committed, see README.md):
  src/still_01.png .. src/still_04.png   source stills (any size; cropped to 16:9)
  src/narration.mp3                      Tamil narration (~13 s)
  fonts/NotoSansTamil-Regular.ttf        Tamil caption font (OFL)
  DejaVu fonts from the system           Latin labels

Outputs (not committed): out/<style>.mp4, out/captions.srt

Usage:
  python3 build_style_samples.py                 # build every style
  python3 build_style_samples.py --only comic_book silent_film
  python3 build_style_samples.py --list          # print style names
"""
import argparse
import glob
import pathlib
import shutil
import subprocess
import sys

try:
    import imageio_ffmpeg  # pip install imageio-ffmpeg (ships a static ffmpeg)
    FF = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FF = shutil.which("ffmpeg") or "ffmpeg"

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "src"
FONTS = HERE / "fonts"
OUT = HERE / "out"
WORK = OUT / "_work"

TAMIL = str(FONTS / "NotoSansTamil-Regular.ttf")
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

W, H, FPS = 1920, 1080, 25
BASE_LEN = 14.2  # 4 clips x 4 s, minus 3 crossfades of 0.6 s

# Tamil narration lines and their timings (from EP06 test narration).
CAPTIONS = [
    (0.0, 3.3, "நான்கு நூற்றாண்டுகளாக ஒரு நகரம் மறைந்திருந்தது."),
    (3.3, 6.0, "எந்தப் படையும் அதைக் கண்டதில்லை."),
    (6.0, 9.6, "எந்த வீரனும் அதன் வாசலைத் தொட்டதில்லை."),
    (9.6, 13.3, "ஆனால் ஒரு நாள், அந்த நகரம் எரிந்தது. ஏன்?"),
]

QUIZ_TEXT = "ஒரு நகரம் ஒரே இரவில்\nஏன் எரிந்தது?\n\nபதில் இறுதியில்!"
TICKER_TEXT = "நிலவன் கதைகள்  |  ஒரு நகரம் மறைந்தது  |  இன்னும் விடை இல்லை  |  "

# Caption placement per layout. "wrap" breaks lines for narrow (vertical) frames.
CAP_MODES = {
    "bottom":  dict(y="h-200", size=56, color="white", box=1),
    "mid":     dict(y="680", size=56, color="white", box=1),
    "center":  dict(y="(h-text_h)/2", size=72, color="white", box=1),
    "kinetic": dict(y="(h-text_h)/2", size=96, color="0xFFD60A", box=0, wrap=26),
    "vbottom": dict(y="h-560", size=52, color="white", box=1, wrap=24),
}

# Posterise by quantising luma/chroma (ffmpeg here has no posterize filter).
POSTER4 = "lutyuv=y='floor(val/64)*64':u='floor(val/32)*32+16':v='floor(val/32)*32+16'"
POSTER5 = "lutyuv=y='floor(val/52)*52':u='floor(val/40)*40+20':v='floor(val/40)*40+20'"

VERTICAL = (
    "[0:v]split=2[bgs][fgs];"
    "[bgs]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
    "boxblur=20:5,eq=brightness=-0.12[bg];"
    "[fgs]scale=1080:-2[fg];"
    "[bg][fg]overlay=0:(H-h)/2[v0]"
)

# Each style: base ("base" or "montage"), filter graph ending in [v0],
# caption mode, whether narration is used, and a one-line description.
STYLES = {
    "cinematic_trailer": dict(
        desc="Letterbox 2.39:1, teal-orange grade, vignette, title bar",
        fc="[0:v]eq=contrast=1.12:saturation=0.9:brightness=-0.02,"
           "colorbalance=rs=0.08:bs=-0.06:rm=0.04:bm=-0.04,vignette=PI/5,"
           "drawbox=x=0:y=0:w=iw:h=110:color=black:t=fill,"
           "drawbox=x=0:y=ih-110:w=iw:h=110:color=black:t=fill,"
           "drawtext=fontfile=@SANS@:text='NILAVAN KADHAIGAL - TRAILER':fontsize=34:"
           "fontcolor=white@0.85:x=(w-text_w)/2:y=40[v0]",
        cap="bottom", audio=True),
    "depth_documentary": dict(
        desc="Slow push-in, desaturated grade, film grain, vignette",
        fc="[0:v]eq=saturation=0.8:contrast=1.06:brightness=-0.02,"
           "noise=alls=10:allf=t,vignette=PI/4[v0]",
        cap="bottom", audio=True),
    "scrapbook_collage": dict(
        desc="Cut-out photo with white border, tilted, on paper background",
        fc="[0:v]scale=1500:844,pad=1580:904:40:30:color=white,"
           "rotate=0.035:c=0xD9CBA8:ow=iw:oh=ih[pic];"
           "color=c=0xC9B48A:s=1920x1080[bg];"
           "[bg][pic]overlay=(W-w)/2:(H-h)/2,noise=alls=8:allf=t[v0]",
        cap="bottom", audio=True),
    "vertical_reel": dict(
        desc="9:16 reel: blurred full-bleed background, centred picture, wrapped captions",
        fc=VERTICAL, cap="vbottom", audio=True),
    "quiz_short": dict(
        desc="9:16 quiz short: question card for the first 3.6 s, then captions",
        fc=VERTICAL + ";[v0]drawtext=fontfile=@TAMIL@:textfile=@QUIZ@:fontsize=64:"
           "fontcolor=white:x=(w-text_w)/2:y=300:line_spacing=18:box=1:"
           "boxcolor=0xD3142A@0.9:boxborderw=40:enable='lt(t,3.6)'[v0]",
        cap="vbottom", audio=True),
    "comic_book": dict(
        desc="Posterised colour multiplied with ink edge lines",
        fc="[0:v]split=2[a][b];"
           "[a]" + POSTER4 + ",eq=saturation=1.5[p];"
           "[b]format=gray,edgedetect=low=0.08:high=0.3,negate,format=yuv420p[e];"
           "[p][e]blend=all_mode=multiply[v0]",
        cap="bottom", audio=True),
    "silent_film": dict(
        desc="1920s look: sepia, 12 fps stutter, grain, intertitles, no sound",
        fc="[0:v]format=rgb24,colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:"
           ".272:.534:.131:0,eq=contrast=1.2:brightness=-0.04,fps=12,fps=25,"
           "noise=alls=14:allf=t,vignette=PI/4,format=yuv420p,"
           "drawbox=x=0:y=0:w=iw:h=ih:color=black@0.25:t=fill[v0]",
        cap="center", audio=False),
    "breaking_news": dict(
        desc="News frame: picture on top, red BREAKING strip, scrolling Tamil ticker",
        fc="[0:v]scale=1920:1080,crop=1920:860:0:0[top];"
           "color=c=0x111111:s=1920x220[low];[top][low]vstack[st];"
           "[st]drawbox=x=0:y=860:w=1920:h=70:color=0xD3142A:t=fill,"
           "drawbox=x=0:y=930:w=1920:h=150:color=0x111111:t=fill,"
           "drawtext=fontfile=@SANS@:text='BREAKING':fontsize=40:fontcolor=white:x=40:y=872,"
           "drawtext=fontfile=@TAMIL@:textfile=@TICKER@:fontsize=54:fontcolor=0xFFD60A:"
           "x='w-mod(t*170,w+1600)':y=935[v0]",
        cap="mid", audio=True),
    "beat_montage": dict(
        base="montage",
        desc="Fast cuts every 0.48 s between the stills",
        fc="[0:v]null[v0]", cap="bottom", audio=True),
    "kinetic_words": dict(
        desc="Dark dimmed frame with large gold kinetic captions",
        fc="[0:v]eq=brightness=-0.3:saturation=0.6,boxblur=8:2[v0]",
        cap="kinetic", audio=True),
    "watercolour_storybook": dict(
        desc="Softened picture multiplied onto a cream paper tone",
        fc="[0:v]boxblur=2:1,unsharp=5:5:0.8,eq=saturation=0.85:brightness=0.06[sm];"
           "color=c=0xF3E7CC:s=1920x1080,format=yuv420p[paper];"
           "[paper][sm]blend=all_mode=multiply:all_opacity=0.45,noise=alls=6:allf=t[v0]",
        cap="bottom", audio=True),
    "edit_breakdown": dict(
        desc="Split frame: original on top, graded + grain on bottom, labelled",
        fc="[0:v]split=2[o][e];"
           "[o]crop=1920:540:0:270[ot];"
           "[e]eq=saturation=0.55:contrast=1.2,colorbalance=bs=0.25:rs=-0.1,"
           "noise=alls=18:allf=t,crop=1920:540:0:270[et];"
           "[ot][et]vstack[st];"
           "[st]drawbox=x=0:y=539:w=iw:h=4:color=white:t=fill,"
           "drawtext=fontfile=@SANS@:text='ORIGINAL':fontsize=44:fontcolor=white:x=40:y=40:"
           "box=1:boxcolor=black@0.6:boxborderw=12,"
           "drawtext=fontfile=@SANS@:text='EDITED (GRADE + GRAIN)':fontsize=44:"
           "fontcolor=0xFFD60A:x=40:y=580:box=1:boxcolor=black@0.6:boxborderw=12[v0]",
        cap=None, audio=True),
    "sci_fi_hud": dict(
        desc="Dark frame with cyan edge-detect overlay, scan line and HUD brackets",
        fc="[0:v]split=2[s1][s2];"
           "[s1]eq=brightness=-0.35:saturation=0.4,format=rgb24[dark];"
           "[s2]format=gray,edgedetect=low=0.06:high=0.2,format=rgb24,"
           "lutrgb=r=0:g=val:b=val[edge];"
           "[dark][edge]blend=all_mode=screen:all_opacity=0.9,"
           "drawbox=x=0:y='mod(t*200,ih)':w=iw:h=3:color=0x7FFFFF@0.6:t=fill,"
           "drawbox=x=60:y=60:w=160:h=160:color=0x7FFFFF@0.8:t=4,"
           "drawtext=fontfile=@MONO@:text='SCAN OK  //  ARCHIVE LINK':fontsize=34:"
           "fontcolor=0x7FFFFF:x=60:y=h-80,format=yuv420p[v0]",
        cap="bottom", audio=True),
    "vhs_camcorder": dict(
        desc="Old camcorder: oversaturated, noise, tracking bar, REC and timestamp",
        fc="[0:v]eq=saturation=1.35:contrast=0.92:brightness=0.02,hue=h=-6,"
           "boxblur=0.6:1,noise=alls=26:allf=t,"
           "drawbox=x=0:y='mod(t*120,ih)':w=iw:h=6:color=white@0.14:t=fill,"
           "drawtext=fontfile=@MONO@:text='REC':fontsize=56:fontcolor=red:x=120:y=90:"
           "enable='lt(mod(t,1),0.6)',"
           "drawtext=fontfile=@MONO@:text='PLAY   12\\:44\\:08   1994.07.12':fontsize=40:"
           "fontcolor=white:x=120:y=h-120[v0]",
        cap="bottom", audio=True),
    "red_blue_poster": dict(
        desc="Two-colour red/blue poster print from the stills",
        fc="[0:v]eq=contrast=1.35:brightness=0.02,format=gray,format=rgb24,"
           "lutrgb=r='val':g='val*0.12':b='255-val',format=yuv420p[v0]",
        cap="center", audio=True),
    "retro_pixel": dict(
        desc="Low-resolution pixel art look with posterised colour",
        fc="[0:v]scale=320:180:flags=neighbor,"+POSTER5+",eq=saturation=1.6,"
           "scale=1920:1080:flags=neighbor[v0]",
        cap="bottom", audio=True),
    "terminal_hacker": dict(
        desc="Green monochrome terminal with scanning line and status text",
        fc="[0:v]format=gray,eq=contrast=1.4:brightness=-0.05,format=rgb24,"
           "lutrgb=r=0:g=val:b=0,"
           "drawbox=x=0:y='mod(t*90,ih)':w=iw:h=2:color=0x00FF66@0.25:t=fill,"
           "drawtext=fontfile=@MONO@:text='> ARCHIVE.LOAD(EP06)':fontsize=34:"
           "fontcolor=0x33FF88:x=60:y=50,"
           "drawtext=fontfile=@MONO@:text='> STATUS\\: DECRYPTING':fontsize=34:"
           "fontcolor=0x33FF88:x=60:y=100,format=yuv420p[v0]",
        cap="bottom", audio=True),
    "slideshow_crossfade": dict(
        desc="Plain reference edit: stills with crossfades, narration and captions",
        fc="[0:v]null[v0]", cap="bottom", audio=True),
}


def run(args):
    cmd = [FF, "-hide_banner", "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"ffmpeg failed:\n{' '.join(cmd)}\n{r.stderr[-1500:]}")


def wrap(text, width):
    lines, cur = [], ""
    for word in text.split(" "):
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = (cur + " " + word).strip()
    lines.append(cur)
    return "\n".join(lines)


def caption_chain(mode):
    m = CAP_MODES[mode]
    parts = []
    for k, (start, end, text) in enumerate(CAPTIONS):
        body = wrap(text, m["wrap"]) if "wrap" in m else text
        tf = WORK / f"cap_{mode}_{k}.txt"
        tf.write_text(body, encoding="utf-8")
        parts.append(
            f"drawtext=fontfile={TAMIL}:textfile={tf}:fontsize={m['size']}"
            f":fontcolor={m['color']}:x=(w-text_w)/2:y={m['y']}:line_spacing=12"
            f":box={m['box']}:boxcolor=black@0.55:boxborderw=22"
            f":enable='between(t,{start},{end})'"
        )
    return ",".join(parts)


def kb_clip(src, frames, zoom, out):
    """Slow push-in on a single still, `frames` frames long."""
    run([
        "-i", str(src),
        "-vf", f"zoompan=z='1+{zoom}*on/{frames}':d={frames}:"
               f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},format=yuv420p",
        "-frames:v", str(frames),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(out),
    ])


def make_assets():
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    stills = sorted(glob.glob(str(SRC / "still_*.*")))[:4]
    if len(stills) < 4:
        sys.exit("Need four stills named src/still_01.* .. src/still_04.*")
    imgs = []
    for i, s in enumerate(stills):
        out = WORK / f"img{i}.png"
        run(["-i", s, "-vf",
             f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1",
             "-frames:v", "1", str(out)])
        imgs.append(out)

    # Base edit: 4 push-ins of 4 s, crossfaded 0.6 s -> 14.2 s
    clips = []
    for i, img in enumerate(imgs):
        c = WORK / f"kb{i}.mp4"
        kb_clip(img, 100, 0.07, c)
        clips.append(c)
    inputs = []
    for c in clips:
        inputs += ["-i", str(c)]
    fc = ("[0:v][1:v]xfade=transition=fade:duration=0.6:offset=3.4[x1];"
          "[x1][2:v]xfade=transition=fade:duration=0.6:offset=6.8[x2];"
          "[x2][3:v]xfade=transition=fade:duration=0.6:offset=10.2[v]")
    run([*inputs, "-filter_complex", fc, "-map", "[v]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         str(WORK / "base.mp4")])

    # Beat montage: 0.48 s cuts, 4 stills x 7 cycles -> 13.4 s
    segs = []
    for i, img in enumerate(imgs):
        s = WORK / f"beat{i}.mp4"
        kb_clip(img, 12, 0.05, s)
        segs.append(s)
    lst = WORK / "beat_list.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs * 7), encoding="utf-8")
    run(["-f", "concat", "-safe", "0", "-i", str(lst),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         str(WORK / "montage.mp4")])

    (WORK / "ticker.txt").write_text(TICKER_TEXT, encoding="utf-8")
    (WORK / "quiz.txt").write_text(QUIZ_TEXT, encoding="utf-8")

    # Sidecar SRT for the captions
    def ts(sec):
        ms = int(round(sec * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    srt = "".join(
        f"{k}\n{ts(a)} --> {ts(b)}\n{t}\n\n"
        for k, (a, b, t) in enumerate(CAPTIONS, 1))
    (OUT / "captions.srt").write_text(srt, encoding="utf-8")


def build(name, style):
    base = WORK / ("montage.mp4" if style.get("base") == "montage" else "base.mp4")
    fc = style["fc"]
    for token, value in {
        "@TAMIL@": TAMIL, "@SANS@": SANS, "@MONO@": MONO,
        "@TICKER@": str(WORK / "ticker.txt"), "@QUIZ@": str(WORK / "quiz.txt"),
    }.items():
        fc = fc.replace(token, value)
    cap = caption_chain(style["cap"]) if style.get("cap") else ""
    chain = f"{fc};[v0]{cap or 'null'}[vout]"

    args = ["-i", str(base)]
    if style["audio"]:
        args += ["-i", str(SRC / "narration.mp3")]
    args += ["-filter_complex", chain, "-map", "[vout]"]
    if style["audio"]:
        args += ["-map", "1:a", "-c:a", "aac", "-b:a", "160k", "-shortest"]
    else:
        args += ["-an", "-t", str(BASE_LEN)]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-maxrate", "10M", "-bufsize", "20M",
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart",
             str(OUT / f"{name}.mp4")]
    run(args)
    print(f"built {name}.mp4")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", metavar="STYLE", help="build only these styles")
    ap.add_argument("--list", action="store_true", help="list style names and exit")
    args = ap.parse_args()

    if args.list:
        for name, s in STYLES.items():
            print(f"{name:24} {s['desc']}")
        return

    names = args.only or list(STYLES)
    unknown = [n for n in names if n not in STYLES]
    if unknown:
        sys.exit(f"Unknown style(s): {', '.join(unknown)}")

    make_assets()
    for name in names:
        build(name, STYLES[name])
    print(f"done: {len(names)} video(s) in {OUT}")


if __name__ == "__main__":
    main()
