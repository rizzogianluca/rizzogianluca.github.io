import sys, numpy as np, cv2
sys.path.insert(0,"/home/claude/work/v2/_src")
from PIL import Image, ImageOps, ImageFilter
V="/home/claude/work/v2/img/hi/"
BASES={
 "h01":[(205,1450),(300,1440),(735,1475),(735,1600),(818,1612),(822,1642),(700,1716),(600,1800),(520,1800),(175,1597),(175,1535),(205,1525)],
 "h53":[(528,1752),(545,1745),(640,1728),(760,1718),(900,1720),(960,1730),(1000,1740),(1040,1748),(1080,1755),(1083,1800),(528,1800)],
 "h12":[(88,1396),(578,1359),(684,1460),(684,1611),(167,1646),(100,1545)],
}
def base_mask(h, shape):
    m=np.zeros(shape,np.uint8)
    if h=="h101":
        cv2.rectangle(m,(372,1378),(625,1555),255,-1)
        cv2.ellipse(m,(498,1378),(127,17),0,0,360,255,-1); cv2.ellipse(m,(498,1555),(127,18),0,0,360,255,-1)
    else: cv2.fillPoly(m,[np.array(BASES[h],np.int32)],255)
    return m
def segment(h):
    src=ImageOps.exif_transpose(Image.open(V+h+".jpg")).convert("RGB"); A=np.asarray(src)
    isn=np.asarray(Image.open(f"out/{h}-mask.png").convert("L"))   # IS-Net + GrabCut mask from the first pass
    H,W=isn.shape; bm=base_mask(h,(H,W))
    top=np.where(bm.any(1))[0][0]
    # sculpture: IS-Net mask above the base, cleaned with GrabCut using it as a prior
    gc=np.full((H,W),cv2.GC_BGD,np.uint8)
    prior=(isn>128).astype(np.uint8); prior[top+25:,:]=0
    sat=cv2.cvtColor(A,cv2.COLOR_RGB2HSV)[...,1]
    gc[cv2.dilate(prior,np.ones((25,25),np.uint8))>0]=cv2.GC_PR_BGD
    gc[(prior>0)]=cv2.GC_PR_FGD
    gc[(cv2.erode(prior,np.ones((21,21),np.uint8))>0)&(sat>40)]=cv2.GC_FGD
    bmd=cv2.dilate((bm>0).astype(np.uint8),np.ones((25,25),np.uint8)); bme=cv2.erode((bm>0).astype(np.uint8),np.ones((21,21),np.uint8))
    gc[(bmd>0)&(gc==cv2.GC_BGD)]=cv2.GC_PR_BGD
    gc[bm>0]=cv2.GC_PR_FGD; gc[bme>0]=cv2.GC_FGD
    bgd=np.zeros((1,65),np.float64); fgd=np.zeros((1,65),np.float64)
    cv2.grabCut(A,gc,None,bgd,fgd,5,cv2.GC_INIT_WITH_MASK)
    fg=((gc==cv2.GC_FGD)|(gc==cv2.GC_PR_FGD)).astype(np.uint8)
    fg=fg&cv2.dilate((isn>128).astype(np.uint8),np.ones((5,5),np.uint8))   # GrabCut may remove, never add, above the base
    if h=="h12":
        chroma=A[...,0].astype(int)-A[...,2].astype(int); r=np.zeros_like(fg); r[1250:1400,180:390]=1
        lum=A.mean(2); fg[(r==1)&(chroma<48)&(lum>70)&(bm==0)]=0
    if h=="h101":
        chroma=A[...,0].astype(int)-A[...,2].astype(int); band=np.zeros_like(fg); band[top-80:top+30,:]=1
        fg[(band==1)&(chroma<24)&(bm==0)]=0
    below=np.zeros_like(fg); below[top+25:,:]=1
    bmt=cv2.dilate((bm>0).astype(np.uint8),np.ones((7,7),np.uint8))
    fg[(below==1)&(bmt==0)]=0            # below the base top: only the drawn base, trimmed by GrabCut
    if h=="h01":                         # wall shadow under the nose: keep only brown (wood) pixels there
        chroma=A[...,0].astype(int)-A[...,2].astype(int); reg=np.zeros_like(fg); reg[1300:1480,690:]=1
        fg[(reg==1)&(chroma<22)]=0
    fg=np.maximum(fg,bme)
    if h=="h53":
        chroma=A[...,0].astype(int)-A[...,2].astype(int); fg[(chroma<12)&(np.arange(fg.shape[0])[:,None]>1650)]=0
    if h=="h01":
        chroma=A[...,0].astype(int)-A[...,2].astype(int); r=np.zeros_like(fg); r[1640:,640:]=1
        fg[(r==1)&(chroma<25)]=0
    fg=cv2.morphologyEx(fg,cv2.MORPH_OPEN,np.ones((5,5),np.uint8))
    n,lab,st,_=cv2.connectedComponentsWithStats(fg,8); keep=(lab==1+np.argmax(st[1:,4])).astype(np.uint8)
    inv=1-keep; n2,l2,s2,_=cv2.connectedComponentsWithStats(inv,4)
    for i in range(1,n2):
        x,y,w,hh,a=s2[i]
        if not(x==0 or y==0 or x+w>=W or y+hh>=H) and a<0.003*H*W: keep[l2==i]=1
    # soft edge with guided filter
    alpha=keep.astype(np.float32)
    try:
        g=cv2.ximgproc.guidedFilter(A.astype(np.float32)/255,alpha,3,1e-3)
        alpha=np.clip(g,0,1); alpha[bme>0]=1
    except Exception: alpha=cv2.GaussianBlur(alpha,(3,3),0)
    alpha=cv2.erode(alpha,np.ones((3,3),np.uint8))
    if h=="h53": alpha=cv2.morphologyEx(alpha,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
    alpha=cv2.GaussianBlur(alpha,(3,3),0)
    # colour decontamination: edge pixels take the colour of the solid interior nearby
    solid=(alpha>0.97).astype(np.float32); Af=A.astype(np.float32)
    num=cv2.blur(Af*solid[...,None],(15,15)); den=cv2.blur(solid,(15,15))[...,None]
    inner=np.where(den>1e-3,num/np.maximum(den,1e-3),Af)
    edge=((alpha>0.02)&(alpha<0.97))[...,None]
    A2=np.where(edge,inner,Af).astype(np.uint8)
    return Image.fromarray(A2), Image.fromarray((alpha*255).astype(np.uint8))
if __name__=="__main__":
    for h in ["h01","h53","h12","h101"]:
        s,m=segment(h); m.save(f"out/{h}-mask2.png"); print(h)
