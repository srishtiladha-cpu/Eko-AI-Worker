"""python3 compose2.py LIVE.mp4 RESULTS_CLIP.mp4 CUTDIR OUT.mp4 CAPTIONS.json"""
import json, subprocess, sys
live, res, cut, out, capf = sys.argv[1:6]
caps = json.load(open(capf)); BG = "0x" + open(f"{cut}/pad.txt").read().strip().lstrip("#")
ENC = ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", "30", "-an"]
def run(a): print(" ".join(a[:6]), "...", flush=True); subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
def card(name, secs, dst):
    run(["-loop", "1", "-t", str(secs), "-i", f"{cut}/card_{name}.png", "-vf",
         f"fade=in:0:15:color=0x{BG[2:]},fade=out:st={secs-0.5}:d=0.5:color=0x{BG[2:]},format=yuv420p", *ENC, dst])
def captioned(src, seg, base_vf, w, x, dur, dst, h=907, y=0):
    ins = ["-i", src]; fl = [f"[0:v]{base_vf},scale={w}:{h},pad=1920:1080:{x}:{y}:{BG}[v0]"]
    for i, (a, b, _, _) in enumerate(caps[seg]):
        ins += ["-i", f"{cut}/cap_{seg}_{i:02d}.png"]
        fl.append(f"[v{i}][{i+1}:v]overlay=0:907:enable='between(t,{a},{b})'[v{i+1}]")
    run([*ins, "-filter_complex", ";".join(fl), "-map", f"[v{len(caps[seg])}]", "-t", str(dur), *ENC, dst])
T = "/tmp/compose2"; import os; os.makedirs(T, exist_ok=True)
card("title", 12, f"{T}/1.mp4")
captioned(live, "live", "fps=30,trim=0:225.3,setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=11,crop=1900:876:0:132", 1920, 0, 236, f"{T}/2.mp4", h=886, y=10)
card("fail", 7, f"{T}/3.mp4")
captioned(res, "results", "fps=30,tpad=stop_mode=clone:stop_duration=2", 1451, 234, 57, f"{T}/4.mp4")
open(f"{T}/list.txt", "w").write("".join(f"file '{T}/{i}.mp4'\n" for i in range(1, 5)))
run(["-f", "concat", "-safe", "0", "-i", f"{T}/list.txt", "-c", "copy", "-movflags", "+faststart", out])
