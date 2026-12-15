"""Builds (live clip cropped to drop the browser bar) the captioned Sunita demo from the live-site screen recording, the local Results-page recording,
and the PNGs from render_cards.js.  python3 compose.py LIVE.mp4 RESULTS.webm /tmp/cut OUT.mp4"""
import json, os, subprocess, sys
live, res, cut, out = sys.argv[1:5]
caps = json.load(open(os.path.join(os.path.dirname(__file__), "captions.json")))
BG = "0x1c0e1b"; ENC = ["-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", "30", "-an"]
def run(a): print(" ".join(a[:6]), "..."); subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
def card(name, secs, dst):
    run(["-loop", "1", "-t", str(secs), "-i", f"{cut}/card_{name}.png", "-vf",
         f"fade=in:0:15,fade=out:st={secs-0.5}:d=0.5,format=yuv420p", *ENC, dst])
def captioned(src, seg, base_vf, w, x, dur, dst, pre=None, h=907, y=0):
    ins = ["-i", src] if pre is None else [*pre, "-i", src]
    fl = [f"[0:v]{base_vf},scale={w}:{h},pad=1920:1080:{x}:{y}:{BG}[v0]"]
    for i, (a, b, _, _) in enumerate(caps[seg]):
        ins += ["-i", f"{cut}/cap_{seg}_{i:02d}.png"]
        fl.append(f"[v{i}][{i+1}:v]overlay=0:907:enable='between(t,{a},{b})'[v{i+1}]")
    run([*ins, "-filter_complex", ";".join(fl), "-map", f"[v{len(caps[seg])}]", "-t", str(dur), *ENC, dst])
T = "/tmp/compose"; os.makedirs(T, exist_ok=True)
card("title", 12, f"{T}/1.mp4")
captioned(live, "live", "fps=30,trim=0:225.3,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=11,crop=1900:878:0:130", 1920, 0, 236, f"{T}/2.mp4", h=886, y=10)
card("fail", 7, f"{T}/3.mp4")
captioned(res, "results", "fps=30,tpad=stop_mode=clone:stop_duration=2", 1451, 234, 57, f"{T}/4.mp4")
open(f"{T}/list.txt", "w").write("".join(f"file '{T}/{i}.mp4'\n" for i in range(1, 5)))
run(["-f", "concat", "-safe", "0", "-i", f"{T}/list.txt", "-c", "copy", "-movflags", "+faststart", out])
