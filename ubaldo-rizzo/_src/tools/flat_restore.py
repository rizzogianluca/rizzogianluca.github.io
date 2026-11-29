import sys, json, numpy as np, cv2
sys.path.insert(0,"/home/claude/work/v2/_src")
from PIL import Image
from enhance import upscale
V="/home/claude/work/v2/img/"
auto=json.load(open("auto.json"))
MANUAL={  # corners TL,TR,BR,BL (None = crop box only)
 "quadri-1":("quad",[(18,25),(568,22),(566,397),(20,400)]), "quadri-2":("quad",[(22,20),(552,12),(556,395),(22,385)]),
 "quadri-11":("quad",[(22,0),(476,0),(478,668),(24,668)]), "quadri-4":("crop",(5,5,532,398)),
 "quadri-mare2":("crop",(0,0,440,358)), "quadri-3":("crop",(10,8,470,585)), "quadri-12":("crop",(0,0,474,676)), "quadri-6":("crop",(12,0,400,584)),
 "quadri-camm1-det":("crop",None), "quadri-grande-det":("crop",None),
 "bassorilievi-cappella-superiore":("quad",[(98,68),(262,68),(306,559),(76,559)]),
 "bassorilievi-cappella-intermedio":("quad",[(50,0),(300,0),(305,574),(60,574)]),
 "bassorilievi-cappella-inferiore":("quad",[(52,0),(302,0),(305,612),(60,612)]),
 "bassorilievi-motivo-cappella":("quad",[(0,72),(630,102),(630,222),(0,210)]),
 "bassorilievi-motivocasa1":("quad",[(0,80),(412,78),(412,325),(0,328)]),
}
INK={"quadri-1","quadri-2","quadri-3","quadri-4","quadri-5","quadri-6","quadri-11","quadri-12","quadri-cav2"}
RELIEF=lambda n:n.startswith("bassorilievi")
def order(q):
    q=np.array(q,np.float32); s=q.sum(1); d=np.diff(q,axis=1).ravel()
    return np.array([q[np.argmin(s)],q[np.argmin(d)],q[np.argmax(s)],q[np.argmax(d)]],np.float32)
def warp(a,q,inset=3):
    q=order(q); w=int(max(np.linalg.norm(q[1]-q[0]),np.linalg.norm(q[2]-q[3]))); h=int(max(np.linalg.norm(q[3]-q[0]),np.linalg.norm(q[2]-q[1])))
    M=cv2.getPerspectiveTransform(q,np.array([[0,0],[w,0],[w,h],[0,h]],np.float32))
    o=cv2.warpPerspective(a,M,(w,h),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    return o[inset:h-inset,inset:w-inset]
def flatfield(a,strength,ink=False):
    f=a.astype(np.float32)/255; L=f.mean(2)
    k=int(max(a.shape[:2])*0.12)|1
    if ink:   # paper level estimated from paper pixels only (normalized convolution), so wide strokes leave no halo
        sig=max(a.shape[:2])*0.05; paper=(L>0.8*cv2.GaussianBlur(L,(0,0),sig*2)).astype(np.float32)
        for _ in range(2):
            base=cv2.GaussianBlur(L*paper,(0,0),sig)/np.maximum(cv2.GaussianBlur(paper,(0,0),sig),1e-3)
            paper=((L>0.82*base)).astype(np.float32)
    else:
        base=cv2.GaussianBlur(L,(k,k),0)
    base=np.maximum(base,0.05)
    gain=(np.median(base)/base)**strength
    return np.clip(f*gain[...,None],0,1)
def neutral_paper(f,target=(0.955,0.94,0.91)):
    L=f.mean(2); paper=f[L>np.percentile(L,70)]; m=np.median(paper,0)
    return np.clip(f*(np.array(target)/m),0,1)
def wb_white(f,strength,target=(0.96,0.94,0.90)):
    L=f.mean(2); m=np.median(f[L>np.percentile(L,93)],0); g=(np.array(target)/m)**strength
    return np.clip(f*g,0,1)
def shadow_fix(f):
    L=cv2.GaussianBlur(f.mean(2),(0,0),9); t,_=cv2.threshold((L*255).astype(np.uint8),0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    sh=(L*255<t).astype(np.uint8); sh=cv2.morphologyEx(sh,cv2.MORPH_OPEN,np.ones((15,15),np.uint8)); sh=cv2.morphologyEx(sh,cv2.MORPH_CLOSE,np.ones((25,25),np.uint8))
    lab=cv2.cvtColor((f*255).astype(np.uint8),cv2.COLOR_RGB2LAB).astype(np.float32)
    lit=lab[sh==0]; dk=lab[sh==1]
    out=lab.copy(); adj=(lab-dk.mean(0))*(lit.std(0)/np.maximum(dk.std(0),1e-3))+lit.mean(0)
    w=cv2.GaussianBlur(sh.astype(np.float32),(0,0),4)[...,None]
    out=out*(1-w)+adj*w
    return cv2.cvtColor(np.clip(out,0,255).astype(np.uint8),cv2.COLOR_LAB2RGB).astype(np.float32)/255
def wb_grey(f,strength):
    m=f.reshape(-1,3).mean(0); g=m.mean(); gains=(g/m)**strength; return np.clip(f*gains,0,1)
def levels(f,lo=0.5,hi=99.6,ink=False):
    L=f.mean(2); a,b=np.percentile(L,lo),np.percentile(L,hi)
    if ink: b=min(b,np.percentile(L,90))
    Ln=np.clip((L-a)/(b-a+1e-6),0,1)
    return np.clip(f*(Ln/np.maximum(L,1e-4))[...,None],0,1)
def clahe(f,clip=1.8,mix=0.5):
    lab=cv2.cvtColor((f*255).astype(np.uint8),cv2.COLOR_RGB2LAB); L=lab[...,0]
    lab[...,0]=(L*(1-mix)+cv2.createCLAHE(clip,(8,8)).apply(L)*mix).astype(np.uint8)
    return cv2.cvtColor(lab,cv2.COLOR_LAB2RGB).astype(np.float32)/255
def sat(f,k):
    hsv=cv2.cvtColor((f*255).astype(np.uint8),cv2.COLOR_RGB2HSV).astype(np.float32); hsv[...,1]=np.clip(hsv[...,1]*k,0,255)
    return cv2.cvtColor(hsv.astype(np.uint8),cv2.COLOR_HSV2RGB).astype(np.float32)/255
def process(n):
    a=np.asarray(Image.open(V+n+".jpg").convert("RGB"))
    mode,arg=MANUAL.get(n,("quad",auto.get(n)))
    if mode=="quad" and arg:
        q=np.array(arg,np.float32)
        if n in ("quadri-5","quadri-cav2"):   # keep a paper margin outside the drawn border
            c=q.mean(0); q=c+(q-c)*1.07; q[:,0]=np.clip(q[:,0],0,a.shape[1]-1); q[:,1]=np.clip(q[:,1],0,a.shape[0]-1)
        ins={"quadri-9":0.035,"quadri-2":0.02}.get(n,0.006)
        a=warp(a,q.tolist(),inset=max(3,int(ins*max(a.shape[:2]))))
    elif mode=="crop" and arg: x0,y0,x1,y1=arg; a=a[y0:y1,x0:x1]
    if n in INK:
        f=flatfield(a,1.0,ink=True); f=neutral_paper(f); f=levels(f,0.3,99.5,ink=True)
        f=np.clip(f*0.97+0.0,0,1); f=neutral_paper(f,(0.95,0.935,0.905))
    elif RELIEF(n):
        if n.endswith("motivocasa1"): a=(shadow_fix(a.astype(np.float32)/255)*255).astype(np.uint8)
        f=flatfield(a,0.7); f=wb_grey(f,0.85); f=levels(f,0.5,99.7); f=clahe(f,2.0,0.55)
        f=np.clip(f*np.array([1.03,1.0,0.96]),0,1)   # warm stone
    else:
        f=flatfield(a,0.35); f=wb_white(f,0.35); f=levels(f,0.3,99.8); f=sat(f,1.04); f=clahe(f,1.3,0.25)
    im=Image.fromarray((f*255).astype(np.uint8))
    big=upscale(im); big.thumbnail((2000,2000),Image.LANCZOS)
    return big
if __name__=="__main__":
    import os; os.makedirs("out",exist_ok=True)
    names=sys.argv[1:] or list(auto.keys())
    for n in names:
        process(n).save(f"out/{n}.jpg",quality=90,progressive=True,optimize=True); print(n,flush=True)
