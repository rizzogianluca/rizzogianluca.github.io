import sys, json, numpy as np, cv2
sys.path.insert(0,"/home/claude/work/v2/_src")
from PIL import Image, ImageOps
from enhance import upscale
src=open("/home/claude/work/flat/flat.py").read(); ns={}
exec(src[:src.index("def process")].replace('auto=json.load(open("auto.json"))','auto={}'),ns)
S="/mnt/user-data/uploads/Downloads/ubaldo-pitture/"
pick=json.load(open("/home/claude/work/flat2/pick.json"))
INK=ns["INK"]; RELIEF=ns["RELIEF"]
def paper_flat(a):
    """ink on paper: remove lighting gradients and the paper's bends/waves, estimated from paper pixels only"""
    f=a.astype(np.float32)/255; L=f.mean(2); H,W=L.shape; base=None
    for frac in (0.06,0.03,0.018):
        sig=max(H,W)*frac
        if base is None: base=cv2.GaussianBlur(L,(0,0),sig*2)
        paper=(L>0.88*base).astype(np.float32)
        paper=cv2.erode(paper,np.ones((9,9),np.uint8))       # keep away from stroke edges and washes
        base=cv2.GaussianBlur(L*paper,(0,0),sig)/np.maximum(cv2.GaussianBlur(paper,(0,0),sig),1e-3)
    base=np.maximum(base,0.05); gain=np.clip(np.median(base)/base,0.75,1.35)
    return np.clip(f*gain[...,None],0,1)
def warp_keep(a,q,inset=3):
    """perspective warp keeping the corner order given (TL,TR,BR,BL of the work), so rotated photos come out upright"""
    w=int(max(np.linalg.norm(q[1]-q[0]),np.linalg.norm(q[2]-q[3]))); h=int(max(np.linalg.norm(q[3]-q[0]),np.linalg.norm(q[2]-q[1])))
    M=cv2.getPerspectiveTransform(np.float32(q),np.float32([[0,0],[w,0],[w,h],[0,h]]))
    o=cv2.warpPerspective(a,M,(w,h),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE); return o[inset:h-inset,inset:w-inset]
def process(n):
    p=pick[n]; a=np.asarray(ImageOps.exif_transpose(Image.open(S+p["src"])).convert("RGB"))
    q=np.array(p["quad"],np.float32); q[:,0]=np.clip(q[:,0],0,a.shape[1]-1); q[:,1]=np.clip(q[:,1],0,a.shape[0]-1)
    if n in ("quadri-5","quadri-cav2"):
        c=q.mean(0); q=c+(q-c)*1.07; q[:,0]=np.clip(q[:,0],0,a.shape[1]-1); q[:,1]=np.clip(q[:,1],0,a.shape[0]-1)
    ins={"quadri-9":0.03,"quadri-2":0.03,"quadri-1":0.014}.get(n,0.006)
    a=warp_keep(a,q,inset=max(3,int(ins*max(a.shape[:2])*0.5)))
    if n in INK:
        f=paper_flat(a); f=ns["neutral_paper"](f); f=ns["levels"](f,0.3,99.5,ink=True); f=ns["neutral_paper"](f,(0.95,0.935,0.905))
    elif RELIEF(n):
        if n.endswith("motivocasa1"): a=(ns["shadow_fix"](a.astype(np.float32)/255)*255).astype(np.uint8)
        f=ns["flatfield"](a,0.7); f=ns["wb_grey"](f,0.85); f=ns["levels"](f,0.5,99.7); f=ns["clahe"](f,2.0,0.55); f=np.clip(f*np.array([1.03,1.0,0.96]),0,1)
    else:
        f=ns["flatfield"](a,0.35); f=ns["wb_white"](f,0.35); f=ns["levels"](f,0.3,99.8); f=ns["sat"](f,1.04); f=ns["clahe"](f,1.3,0.25)
    im=Image.fromarray((f*255).astype(np.uint8))
    if max(im.size)<1600: im=upscale(im)
    im.thumbnail((2000,2000),Image.LANCZOS); return im
if __name__=="__main__":
    import os; os.makedirs("out",exist_ok=True)
    for n in (sys.argv[1:] or list(pick.keys())):
        process(n).save(f"out/{n}.jpg",quality=90,progressive=True,optimize=True); print(n,flush=True)
