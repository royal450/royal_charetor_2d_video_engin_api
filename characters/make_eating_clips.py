#!/usr/bin/env python3
"""Eating (baith ke khana) clips from Google Flow videos.
Loop-trim bina jhatka (pose-match start/end), transparent WebM left/right flip,
white-patch strict QC har frame (alpha flood-fill + white_fix).
Ramu: Flow video galat character (ladka) - redo baki. Sethani: credit refresh
23 Dec 2026 9:49 IST ke baad baki."""
import subprocess, json, os, sys
import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.expanduser("~/workspace/character-pack/qc-white-fix"))
from white_fix import fix_frame

ROOT = os.path.expanduser("~/workspace")
W, H, FPS = 1280, 720, 24
# folder, prefix, source, loop start, loop end (exclusive, pose-match)
JOBS = [
    ("harilal", "harilal",
     "browser_downloads/sess-1370780519/browser-download-20261222T154317.685664526Z-5-Character_eating_from_thali_68567daf.mp4", 32, 68),
    ("dhani-lala", "dhani-lala",
     "browser_downloads/sess-1370780519/browser-download-20261222T154223.123490321Z-3-Character_eating_from_thali_3fafc059.mp4", 4, 70),
    ("gaon-baba", "gaon-baba",
     "browser_downloads/sess-1370780519/browser-download-20261222T154207.865705810Z-2-Man_eating_from_thali_985afe15.mp4", 29, 66),
]

def decode(path):
    p = subprocess.run(["ffmpeg","-v","error","-i",path,"-f","rawvideo",
                        "-pix_fmt","rgb24","-"], capture_output=True, check=True)
    fr = np.frombuffer(p.stdout, dtype=np.uint8)
    n = fr.size // (W*H*3)
    return fr[:n*W*H*3].reshape(n,H,W,3)

def alpha_of(frame):
    fr = frame.astype(np.int16)
    cand = ((255-fr.min(axis=2)) <= 12) & ((fr.max(axis=2)-fr.min(axis=2)) <= 12)
    lab, k = ndimage.label(cand)
    border = set(np.unique(np.concatenate(
        [lab[0,:],lab[-1,:],lab[:,0],lab[:,-1]])).tolist()) - {0}
    bg = np.isin(lab, list(border)) if border else np.zeros_like(cand)
    sat = fr.max(axis=2)-fr.min(axis=2)
    ground = (fr.min(axis=2) >= 195) & (sat <= 18)
    ground[:675,:] = False
    bg = bg | ground
    fg = ndimage.binary_erosion(~bg, iterations=2)
    a = ndimage.gaussian_filter(fg.astype(np.float32), 0.7)
    return np.clip(a,0,1)

def encode(frames, path):
    h,w = frames[0].shape[:2]
    cmd = ["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgba",
           "-s",f"{w}x{h}","-r",str(FPS),"-i","-","-an",
           "-c:v","libvpx-vp9","-pix_fmt","yuva420p","-b:v","0","-crf","30",
           "-auto-alt-ref","0","-lag-in-frames","0","-deadline","good",
           "-cpu-used","2",path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in frames: p.stdin.write(np.ascontiguousarray(f).tobytes())
    p.stdin.close(); p.wait(); assert p.returncode==0, path

def white_qc(rgba_frames):
    """Opaque near-white pixels jo background patch lagte hain (kapde safed ho sakte
    hain isliye sirf count report; asli check blue proof sheet par aankh se)."""
    worst = 0
    for f in rgba_frames:
        rgb = f[:,:,:3].astype(np.int16); a = f[:,:,3]
        white = (rgb.min(axis=2) >= 248) & ((rgb.max(axis=2)-rgb.min(axis=2)) <= 8) & (a > 200)
        lab,k = ndimage.label(white)
        if k:
            sizes = ndimage.sum(white, lab, range(1,k+1))
            worst = max(worst, int(sizes.max()))
    return worst

def main():
    proof = []
    for folder, prefix, src, s, e in JOBS:
        frames = decode(os.path.join(ROOT,src))
        loop_diff = float(np.abs(frames[s].astype(np.float32)-frames[e].astype(np.float32)).mean())
        seg = list(frames[s:e])
        alphas = [alpha_of(f) for f in seg]
        xs = [np.where(a>0.5)[1] for a in alphas]
        ys = [np.where(a>0.5)[0] for a in alphas]
        x0 = max(0, min(x.min() for x in xs)-14); x1 = min(W, max(x.max() for x in xs)+15)
        if (x1-x0)%2: x1 += 1
        rgba = [fix_frame(np.dstack([f,(a*255).astype(np.uint8)])[:,x0:x1])
                for f,a in zip(seg,alphas)]
        wq = white_qc(rgba)
        outdir = os.path.join(ROOT,"character-pack",folder)
        meta_new = []
        for side in ("right","left"):
            use = rgba if side=="right" else [np.fliplr(f) for f in rgba]
            fname = f"{prefix}-{side}-khana-khana.webm"
            path = os.path.join(outdir,fname)
            encode(use,path)
            meta_new.append({"file":fname,"width":int(x1-x0),"height":H,
                             "frames":len(use),"fps":FPS,"bytes":os.path.getsize(path),
                             "loop_start_end_diff":round(loop_diff,2),
                             "source":"Google Flow eating video, baith ke thali se khana"})
            print(fname, x1-x0, len(use), os.path.getsize(path),
                  "loopdiff",round(loop_diff,2),"whiteblob",wq)
            if side=="right":
                proof.append((f"{prefix} start", use[0]))
                proof.append((f"{prefix} mid", use[len(use)//2]))
                proof.append((f"{prefix} end", use[-1]))
        # json update
        jpath = os.path.join(outdir, f"{prefix}.json")
        meta = json.load(open(jpath)) if os.path.exists(jpath) else {"character":prefix,"clips":[]}
        names = {m["file"] for m in meta_new}
        meta["clips"] = [c for c in meta.get("clips",[]) if c["file"] not in names] + meta_new
        meta["clips"].sort(key=lambda c:c["file"])
        meta["eating_note"] = ("Baith ke khana-khana clip 2026-12-22 Flow se bana, loop bina jhatka. "
                               "Ramu eating redo baki (Flow video galat ladka character). "
                               "Sethani Tumpa eating credit refresh 23 Dec 2026 9:49 IST ke baad baki.")
        json.dump(meta, open(jpath,"w"), indent=2)
    cols, pw, ph = 3, 520, 760
    rows = (len(proof)+cols-1)//cols
    sheet = Image.new("RGB",(pw*cols,ph*rows),(70,130,200)); dr = ImageDraw.Draw(sheet)
    for i,(label,frame) in enumerate(proof):
        img = Image.fromarray(frame,"RGBA"); img.thumbnail((pw-20,ph-50))
        cx=(i%cols)*pw+(pw-img.width)//2; cy=(i//cols)*ph+40+(ph-50-img.height)
        sheet.paste(img,(cx,cy),img)
        dr.text(((i%cols)*pw+10,(i//cols)*ph+10),label,fill=(255,255,255))
    sheet.save(os.path.join(ROOT,"character-pack","eating-clip-proof.png"))
    print("proof saved")

if __name__=="__main__":
    main()
