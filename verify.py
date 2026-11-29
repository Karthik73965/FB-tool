"""Quality check for a finished clip: every camera cut must change on exactly one frame (no flash frames).

    .venv\\Scripts\\python verify.py "C:\\path\\to\\video.mp4"     (checks video_9x16.mp4 next to it)
Exit code 0 = clean, 1 = problems found (times printed), 2 = bad arguments or missing files."""
import json, os, subprocess, sys
import numpy as np
import reframe


def jumps(path, w, h):
    raw = subprocess.run([reframe.ffmpeg_exe(), "-v", "error", "-i", path, "-vf", f"scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    return np.r_[0, np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))]


def check(out, analysis_path, edits):
    """-> (cuts checked, frames, seconds, sorted flash-frame times in s)"""
    do = jumps(out, 54, 96)
    a = json.load(open(analysis_path))
    plan, cuts = reframe.make_plan(a, edits)
    fps = a["fps"]
    d = np.r_[do, 0, 0, 0]

    def spike(i, around):           # a flash frame stands out; camera motion into / out of a cut ramps
        return d[i] > 2 * max(d[j] for j in around if 0 <= j < len(do)) + 5
    bad = [round(c / fps, 2) for c in cuts[1:-1] if c + 2 < len(do) and
           ((d[c - 1] > 15 and spike(c - 1, (c - 3, c - 2))) or (d[c + 1] > 15 and spike(c + 1, (c + 2, c + 3))))]

    # frames where the plan itself moves the crop (a pan or zoom between speakers) change a lot on purpose
    def moving(i):
        p, q = plan[min(i, len(plan) - 1)], plan[min(i - 1, len(plan) - 1)]
        return p["m"] == q["m"] == "face" and max(abs(p["x"] - q["x"]), abs(p["y"] - q["y"]),
                                                   abs(p["z"] - q["z"]) / 4) > 0.002
    dbl = [round(i / fps, 2) for i in range(1, len(do) - 1)
           if d[i] > 20 and d[i + 1] > 20 and not (moving(i) or moving(i + 1))
           and min(d[i], d[i + 1]) > 2 * max(d[i - 1], d[i + 2]) + 5]
    # garbled picture (e.g. frames read at the wrong size): big changes on every frame for 1.5 s or more
    run, garbled = 0, []
    for i in range(len(do)):
        run = run + 1 if do[i] > 20 else 0
        if run >= 45:
            garbled.append(round(i / fps, 2))
    return len(cuts) - 2, len(do), len(do) / fps, sorted(set(bad + dbl + garbled))


def fail(msg):
    """Usage / setup errors exit with 2, so they can't be mistaken for 'flash frames found' (1)."""
    print(f"verify: ERROR - {msg}", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if len(sys.argv) > 1 else 2)
    src = os.path.abspath(sys.argv[1])
    name = os.path.splitext(os.path.basename(src))[0]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(src), f"{name}_9x16.mp4")
    work = os.path.join(reframe.HERE, "work", name)
    analysis_path = os.path.join(work, "analysis.json")
    if not os.path.exists(out):
        fail(f"finished clip not found: {out} (run make_clip.bat first)")
    if not os.path.exists(analysis_path):
        fail(f"analysis not found: {analysis_path} (run make_clip.bat on this video first)")
    edits_path = os.path.join(os.path.dirname(src), f"{name}.edits.json")
    try:
        edits = json.load(open(edits_path)) if os.path.exists(edits_path) else {}
    except json.JSONDecodeError as e:
        fail(f"{edits_path} is not valid JSON: {e}")
    n_cuts, n_frames, secs, problems = check(out, analysis_path, edits)
    print(f"verify: {n_cuts} cuts checked, {n_frames} frames ({secs:.2f}s)")
    if problems:
        print("PROBLEMS - flash frames at (s):", problems)
        sys.exit(1)
    print("verify: OK - no flash frames")
