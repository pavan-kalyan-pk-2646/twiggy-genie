"""Original Genie character for Twiggy Genie. Signed-distance sculpt -> marching cubes -> GLB. Run: venv/bin/python genie.py"""
import bpy, numpy as np, math, sys
from skimage.measure import marching_cubes
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
MID,VIO,OCE,GOLD,COR,IVO=[tuple(((int(h[i:i+2],16)/255)**2.2) for i in(0,2,4)) for h in("160D35","5427A8","087EAB","F3A629","E85D46","F4E9D5")]
mix=lambda a,b,t:tuple(a[i]*(1-t)+b[i]*t for i in range(3))

# ---- sdf (x right, y toward viewer is -y in Blender, z up) ----
V=lambda *a:np.array(a,float)
def sm(a,b,k): h=np.clip(.5+.5*(b-a)/k,0,1); return b*(1-h)+a*h-k*h*(1-h)
def cut(a,b,k): return -sm(-a,b,k)            # a minus b
def cap(P,a,b,ra,rb=None):
    rb=ra if rb is None else rb; ba=b-a; t=np.clip(((P-a)@ba)/(ba@ba),0,1); return np.linalg.norm(P-a-t[...,None]*ba,axis=-1)-(ra+(rb-ra)*t)
def ell(P,c,r): q=(P-c); k0=np.linalg.norm(q/r,axis=-1); k1=np.linalg.norm(q/(np.array(r)**2),axis=-1)+1e-9; return k0*(k0-1)/k1
def tor(P,c,R,r,rx=0,ry=0,sy=1.0):
    q=P-c; cx,sx=math.cos(rx),math.sin(rx); y=q[...,1]*cx+q[...,2]*sx; z=-q[...,1]*sx+q[...,2]*cx; x=q[...,0]
    cy,sy_=math.cos(ry),math.sin(ry); x,z=x*cy+z*sy_,-x*sy_+z*cy
    return np.sqrt((np.sqrt(x**2+(y/sy)**2)-R)**2+z**2)-r
def mesh(name,f,lo,hi,step,color,mat,parent=None,pivot=(0,0,0),deci=1.0):
    lo,hi=np.array(lo,float),np.array(hi,float); n=((hi-lo)/step).astype(int)+1
    g=np.stack(np.meshgrid(*[lo[i]+np.arange(n[i])*step for i in range(3)],indexing='ij'),-1)
    d=f(g); v,fc,_,_=marching_cubes(d.astype(np.float32),0,spacing=(step,)*3); v+=lo
    m=bpy.data.meshes.new(name); m.from_pydata((v-np.array(pivot)).tolist(),[],fc[:,::-1].tolist()); m.update()
    if (np.sum(np.cross(v[fc[:,1]]-v[fc[:,0]],v[fc[:,2]]-v[fc[:,0]])*(v[fc[:,0]]-v.mean(0)))>0): pass
    o=bpy.data.objects.new(name,m); bpy.context.collection.objects.link(o)
    for p in m.polygons:p.use_smooth=True
    s=o.modifiers.new('s','SMOOTH');s.iterations=4;s.factor=.5
    if deci<1: q=o.modifiers.new('d','DECIMATE');q.ratio=deci
    dg=bpy.context.evaluated_depsgraph_get(); m2=bpy.data.meshes.new_from_object(o.evaluated_get(dg)); o.modifiers.clear(); o.data=m2
    bm=m2; ca=bm.color_attributes.new('Col','BYTE_COLOR','POINT') if callable(color) else None
    if ca:
        for i,vv in enumerate(bm.vertices): ca.data[i].color=(*color(vv.co+Vector(pivot)),1)
        bm.color_attributes.active_color=ca
    bm.materials.append(mat); o.location=pivot
    if parent: o.parent=parent; o.location=Vector(pivot)-Vector(parent['world'])
    o['world']=list(pivot); return o
def material(n,c=(1,1,1),r=.5,me=0,em=None,es=1,vc=False,sheen=0,alpha=1):
    m=bpy.data.materials.new(n);m.use_nodes=True;b=next(x for x in m.node_tree.nodes if x.type=='BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value=(*c,1);b.inputs['Roughness'].default_value=r;b.inputs['Metallic'].default_value=me
    if em: b.inputs['Emission Color'].default_value=(*em,1);b.inputs['Emission Strength'].default_value=es
    if vc:
        a=m.node_tree.nodes.new('ShaderNodeVertexColor');a.layer_name='Col';m.node_tree.links.new(a.outputs[0],b.inputs['Base Color'])
    return m
skin=material('Skin',r=.42,vc=True); gold=material('Gold',(.95,.56,.12),.24,1); cloth=material('Cloth',r=.75,vc=True)
dark=material('Hair',(.018,.008,.05),.35); white=material('EyeWhite',IVO,.18); iris=material('Iris',(.95,.45,.05),.2,em=(.9,.4,.03),es=.5); black=material('Pupil',(.004,.002,.01),.1)
ruby=material('Jewel',(.75,.03,.05),.08,0,em=(.6,.02,.03),es=.35); mouth=material('Mouth',(.09,.008,.03),.5); spark=material('Spark',(1,1,1),.1,em=(1,1,1),es=1.5)
plume=material('Plume',r=.5,vc=True)

SK_L=mix(VIO,(.46,.24,.95),.55); 
def skincol(p):
    z=p.z; base=mix(SK_L,OCE,max(0,min(1,(0.35-z)/1.6))); 
    return mix(base,(.10,.55,.85),max(0,min(1,(-1.0-z)/.9))*.8)
root=bpy.data.objects.new('Genie',None); bpy.context.collection.objects.link(root); root['world']=[0,0,0]

# ---- tail + torso ----
T=[(0,0,.15,.34),(.03,.02,-.15,.33),(.10,.05,-.5,.30),(.12,.06,-.85,.25),(.02,.02,-1.2,.20),(-.16,-.04,-1.48,.155),(-.24,-.04,-1.72,.115),(-.14,.02,-1.92,.08),(.05,.05,-2.0,.05),(.2,.03,-1.93,.028),(.25,.0,-1.82,.012)]
def torso(P,o=0):
    d=ell(P,V(0,0,.88),(.52,.32,.42))                 # chest
    d=sm(d,ell(P,V(0,-.03,.45),(.37,.28,.38)),.18)    # belly
    d=sm(d,cap(P,V(-.46,.02,1.06),V(.46,.02,1.06),.17),.16)
    d=sm(d,ell(P,V(-.2,-.2,.93),(.21,.13,.16)),.08); d=sm(d,ell(P,V(.2,-.2,.93),(.21,.13,.16)),.08)
    return d-o
def body(P):
    d=torso(P)
    for a,b in zip(T,T[1:]): d=sm(d,cap(P,V(*a[:3]),V(*b[:3]),a[3],b[3]),.17)
    d=sm(d,cap(P,V(0,.02,1.1),V(0,-.01,1.42),.15,.135),.1)
    return d
B=mesh('Body',body,(-.8,-.6,-2.15),(.8,.55,1.55),.022,skincol,skin,root,deci=.55)
def vest(P):
    d=torso(P,.045); d=np.maximum(d,-(torso(P,.0)))
    w=.10+.16*np.clip((P[...,2]-.3)/.8,0,1)
    front=np.maximum(np.abs(P[...,0])-w,P[...,1]-.0); d=np.maximum(d,-front)
    d=np.maximum(d,.20-P[...,2]); d=np.maximum(d,-(np.linalg.norm(P-V(0,-.03,1.36),axis=-1)-.27))
    for s in(-1,1): d=np.maximum(d,-(cap(P,V(s*.6,.02,1.0),V(s*.9,.02,.9),.19)))
    return d-.006
def vestcol(p):
    w=.10+.16*max(0,min(1,(p.z-.3)/.8)); trim=(abs(p.x)<w+.055 and p.y<0) or p.z<.26
    k=.5+.5*math.sin(p.x*42)*math.sin(p.z*42); return mix(mix(COR,(.45,.03,.05),.5),GOLD,.55) if k>.93 else mix(COR,(.55,.05,.06),.45)
mesh('Vest',vest,(-.8,-.6,.1),(.8,.55,1.4),.016,vestcol,cloth,root,deci=.6)
def piping(P):
    w=.10+.16*np.clip((P[...,2]-.3)/.8,0,1); s=torso(P,.052)
    d=np.sqrt(s**2+(np.abs(P[...,0])-w-.004)**2*.95)-.021; d=np.maximum(d,P[...,1]); d=np.maximum(d,.22-P[...,2]); d=np.maximum(d,-(np.linalg.norm(P-V(0,-.03,1.36),axis=-1)-.26))
    n=np.sqrt(s**2+(np.linalg.norm(P-V(0,-.03,1.36),axis=-1)-.275)**2)-.021; n=np.maximum(n,-np.where(P[...,1]<0,np.abs(P[...,0])-w,1.)); return np.minimum(d,n)
mesh('Piping',piping,(-.5,-.55,.18),(.5,.4,1.5),.0095,None,gold,root,deci=.35)
def sash(P):
    d=np.full(P.shape[:-1],9.)
    for i,(z,r) in enumerate([(.24,.335),(.16,.345),(.08,.345)]): d=sm(d,tor(P,V(.0,0,z),r,.055,rx=.10-.07*i,ry=.05*(i-1),sy=.93),.02)
    d=sm(d,cap(P,V(.2,-.3,.12),V(.3,-.40,-.22),.06,.075),.04); d=sm(d,cap(P,V(.15,-.31,.12),V(.13,-.42,-.32),.05,.07),.04); return d
mesh('Sash',sash,(-.5,-.55,-.45),(.5,.5,.4),.016,lambda p:mix((.95,.5,.08),(.75,.28,.03),.5+.5*math.sin(p.z*60+p.x*6)),cloth,root,deci=.6)
mesh('Buckle',lambda P:ell(P,V(0,-.385,.16),(.10,.05,.10)),(-.2,-.5,0),(.2,-.25,.3),.012,None,gold,root,deci=.5)
mesh('BuckleGem',lambda P:ell(P,V(0,-.43,.16),(.05,.03,.05)),(-.1,-.5,.05),(.1,-.35,.27),.008,None,ruby,root,deci=.5)
def neck(P):
    d=tor(P,V(0,-.08,1.235),.232,.026,rx=.50)
    d=np.minimum(d,tor(P,V(0,-.085,1.165),.30,.02,rx=.62))
    for i in range(-3,4): a=i*.30; d=np.minimum(d,np.linalg.norm(P-V(math.sin(a)*.27,-.085-math.cos(a)*.285,.965+(1-math.cos(a))*.42),axis=-1)-(.042 if i==0 else .030))
    return d
mesh('Necklace',neck,(-.45,-.5,.85),(.45,.4,1.5),.011,None,gold,root,deci=.35)

# ---- head (own pivot at neck) ----
H=bpy.data.objects.new('Head',None);bpy.context.collection.objects.link(H);H.parent=root;H.location=(0,0,1.42);H['world']=[0,0,1.42]
hz=1.80
def head(P):
    d=ell(P,V(0,0,hz+.04),(.335,.335,.36))
    d=sm(d,ell(P,V(0,-.07,hz-.21),(.225,.215,.19)),.14)           # jaw
    for s in(-1,1):
        d=sm(d,ell(P,V(s*.185,-.205,hz-.10),(.105,.09,.085)),.07) # cheeks
        d=cut(d,ell(P,V(s*.135,-.36,hz+.055),(.105,.085,.10)),.05)
        d=sm(d,cap(P,V(s*.05,-.30,hz+.18),V(s*.21,-.26,hz+.18),.032,.02),.05)
        e=cap(P,V(s*.31,.01,hz+.0),V(s*.52,.09,hz+.20),.075,.012); e=sm(e,ell(P,V(s*.335,0,hz-.03),(.05,.06,.09)),.05); e=cut(e,cap(P,V(s*.37,-.06,hz+.02),V(s*.47,.01,hz+.13),.03,.008),.03); d=sm(d,e,.04)
    d=sm(d,cap(P,V(0,-.33,hz+.07),V(0,-.415,hz-.055),.032,.05),.05)  # nose
    for s in(-1,1): d=sm(d,ell(P,V(s*.042,-.375,hz-.07),(.034,.036,.028)),.03)
    d=sm(d,ell(P,V(0,-.275,hz-.262),(.085,.045,.022)),.03)  # lower lip
    d=sm(d,cap(P,V(0,.0,hz-.42),V(0,.0,hz-.2),.13),.08)
    return d
def headcol(p):
    c=skincol(p); q=math.exp(-((abs(p.x)-.2)**2+(p.z-(hz-.10))**2)/.006)*(p.y<-.1); n=math.exp(-(p.x**2+(p.z-(hz-.06))**2)/.004)*(p.y<-.33)
    return mix(c,(.62,.12,.55),.35*q+.25*n)
mesh('HeadMesh',head,(-.62,-.55,1.3),(.62,.45,2.3),.0145,headcol,skin,H,deci=.6)
for s,n in((-1,'R'),(1,'L')):
    ex,ey,ez=s*.135,-.262,hz+.045
    def ball(nm,c,r,mat,par,seg=28):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=seg,ring_count=seg//2,radius=1); o=bpy.context.object;o.name=nm;o.scale=r;bpy.ops.object.transform_apply(location=False,scale=True)
        for p in o.data.polygons:p.use_smooth=True
        o.data.materials.append(mat);o.parent=par;o.location=Vector(c)-Vector(par['world']);o['world']=list(c);return o
    E=ball('Eye'+n,(ex,ey,ez),(.092,.085,.098),white,H)
    ball('Iris'+n,(ex-s*.008,ey-.058,ez-.002),(.063,.036,.068),iris,E); ball('Pupil'+n,(ex-s*.008,ey-.076,ez-.002),(.036,.021,.042),black,E); ball('Glint'+n,(ex+.018,ey-.092,ez+.024),(.014,.008,.015),spark,E,12)
    # upper lid: a skin-coloured shell; scale.z drives the blink
    L=mesh('Lid'+n,lambda P:np.maximum(np.maximum(ell(P,V(ex,ey,ez),(.102,.096,.106)),-ell(P,V(ex,ey,ez),(.093,.087,.098))),(ez+.066-.14*(np.abs(P[...,0])-abs(ex)))-P[...,2]),(ex-.13,ey-.13,ez-.05),(ex+.13,ey+.1,ez+.13),.0055,lambda p:mix(skincol(p),(.25,.05,.5),.45),skin,H,(ex,ey,ez),deci=.5)
    mesh('Brow'+n,lambda P:sm(cap(P,V(s*.05,-.335,hz+.195),V(s*.15,-.318,hz+.215),.019,.024),cap(P,V(s*.15,-.318,hz+.215),V(s*.262,-.245,hz+.155),.024,.006),.02),(min(s*.0,s*.32),-.42,hz+.1),(max(s*.0,s*.32),-.18,hz+.28),.0075,None,dark,H,(s*.15,-.33,hz+.22),deci=.5)
    ball('Earring'+n,(s*.36,-.02,hz-.14),(.03,.03,.03),gold,H,14)
    bpy.ops.mesh.primitive_torus_add(major_radius=.055,minor_radius=.011,major_segments=28,minor_segments=8);o=bpy.context.object;o.name='Hoop'+n;o.rotation_euler=(math.pi/2,0,.5*s);o.data.materials.append(gold);o.parent=H;o.location=(s*.36,-.02,hz-.22-1.42)
    for p in o.data.polygons:p.use_smooth=True
    # moustache: a rising curl
    pts=[(s*(.012),-.372,hz-.135,.022),(s*.075,-.375,hz-.155,.034),(s*.15,-.335,hz-.158,.028),(s*.225,-.285,hz-.125,.02),(s*.275,-.25,hz-.065,.014),(s*.275,-.245,hz-.015,.010),(s*.24,-.262,hz-.005,.007)]
    def mst(P):
        d=np.full(P.shape[:-1],9.)
        for a,b in zip(pts,pts[1:]): d=sm(d,cap(P,V(*a[:3]),V(*b[:3]),a[3],b[3]),.015)
        return d
    mesh('Moustache'+n,mst,(min(s*-.02,s*.33),-.45,hz-.22),(max(s*-.02,s*.33),-.2,hz+.05),.0075,None,dark,H,(0,-.36,hz-.14),deci=.5)
mesh('Beard',lambda P:sm(cap(P,V(0,-.255,hz-.345),V(0,-.285,hz-.43),.055,.034),cap(P,V(0,-.285,hz-.43),V(.03,-.33,hz-.52),.034,.004),.03),(-.12,-.42,hz-.6),(.12,-.15,hz-.22),.0075,None,dark,H,deci=.5)
mesh('Mouth',lambda P:np.maximum(ell(P,V(0,-.285,hz-.185),(.105,.042,.062)),-ell(P,V(0,-.29,hz-.135),(.17,.2,.052))),(-.14,-.36,hz-.27),(.14,-.22,hz-.12),.005,None,mouth,H,(0,-.292,hz-.19),deci=.5)
mesh('Teeth',lambda P:np.maximum(np.maximum(ell(P,V(0,-.288,hz-.185),(.092,.044,.055)),-ell(P,V(0,-.29,hz-.135),(.17,.2,.055))),(hz-.207)-P[...,2]),(-.14,-.36,hz-.27),(.14,-.22,hz-.12),.004,None,white,H,(0,-.292,hz-.19),deci=.5)
# turban: crossed wraps over a dome, peak, jewel, plume
def turban(P):
    P=P-V(0,0,.075)
    d=ell(P,V(0,.03,hz+.33),(.35,.35,.25))
    for z,r,t,rx,ry in[(.225,.315,.085,.16,.10),(.25,.32,.082,.05,-.16),(.345,.31,.08,.10,.20),(.40,.275,.078,.0,-.22),(.48,.215,.072,.05,.18)]: d=sm(d,tor(P,V(0,.03,hz+z),r,t,rx=rx,ry=ry),.012)
    d=sm(d,ell(P,V(.02,.03,hz+.60),(.10,.10,.10)),.05); d=sm(d,cap(P,V(.1,.33,hz+.2),V(.22,.42,hz-.35),.09,.05),.08)
    return np.maximum(d,-ell(P,V(0,-.02,hz+.02),(.30,.32,.30)))
mesh('Turban',turban,(-.55,-.5,hz-.45),(.55,.6,hz+.86),.0155,lambda p:mix((.97,.62,.14),(.80,.25,.03),(.5+.5*math.sin(p.z*46+p.x*14+p.y*5))**2*.75),cloth,H,deci=.6)
mesh('TurbanJewel',lambda P:ell(P,V(0,-.415,hz+.405),(.05,.03,.065)),(-.1,-.5,hz+.27),(.1,-.3,hz+.53),.007,None,ruby,H,deci=.5)
mesh('TurbanSetting',lambda P:np.minimum(np.minimum(tor(P,V(0,-.40,hz+.405),.066,.014,rx=math.pi/2),np.linalg.norm(P-V(0,-.40,hz+.30),axis=-1)-.022),ell(P,V(0,-.395,hz+.405),(.075,.02,.085))),(-.12,-.5,hz+.22),(.12,-.3,hz+.53),.007,None,gold,H,deci=.4)
def feather():
    vs,fs,cs=[],[],[];n=26
    for i in range(n+1):
        t=i/n; bend=.10*math.sin(t*2.4); w=.125*math.sin(math.pi*min(1,t*1.02)**.85)**.8*(.35+.65*t)+.004; z=hz+.50+t*.62; y=-.40+.18*t+.30*t*t
        for j in range(-4,5):
            u=j/4; vs.append((bend+u*w,y+.03*u*u,z-abs(u)*.05*(1-t))); r=math.hypot(u*w/.075,(t-.74)/.13)
            cs.append((.02,.02,.16) if r<.42 else (.03,.45,.75) if r<.75 else (.95,.55,.08) if r<1.05 else mix((.02,.28,.30),(.06,.55,.38),.5+.5*math.sin(t*50+abs(u)*6)))
    for i in range(n):
        for j in range(8): a=i*9+j; fs.append((a,a+1,a+10,a+9))
    m=bpy.data.meshes.new('Feather');m.from_pydata([(x,y+.40,z-(hz+.50)) for x,y,z in vs],[],fs);ca=m.color_attributes.new('Col','BYTE_COLOR','POINT')
    for i,c in enumerate(cs): ca.data[i].color=(*c,1)
    m.color_attributes.active_color=ca;m.materials.append(plume); plume.use_backface_culling=False
    for p in m.polygons:p.use_smooth=True
    o=bpy.data.objects.new('Feather',m);bpy.context.collection.objects.link(o);o.parent=H;o.location=(0,-.40,hz+.50-1.42)
feather()

# ---- arms: Arm{L,R} pivot at shoulder, Fore{L,R} pivot at elbow ----
def hand(P,w,d,up,side):
    """w wrist, d finger direction, up = palm normal, side = across the palm toward the thumb"""
    c=w+d*.12; r=cap(P,w,w+d*.08,.062,.07)
    for k in(-.045,-.015,.015,.045): r=sm(r,cap(P,w+d*.08+side*k,w+d*.17+side*k*1.15,.042,.036),.03)
    for i,(k,l) in enumerate([(-.066,.15),(-.022,.18),(.022,.19),(.066,.165)]):
        a=w+d*.17+side*k; b=a+d*l*.55+up*.012+side*k*.10; e=b+d*l*.42+up*.05+side*k*.15
        r=np.minimum(r,sm(cap(P,a,b,.031,.027),cap(P,b,e,.027,.02),.012)) if i else sm(r,sm(cap(P,a,b,.031,.027),cap(P,b,e,.027,.02),.012),.01)
        r=sm(r,cap(P,a-d*.04,a+d*.02,.034),.02)
    a=w+d*.05+side*.055; b=a+side*.075+d*.07+up*.03; e=b+d*.09+side*.02+up*.03
    return sm(r,sm(cap(P,a,b,.038,.03),cap(P,b,e,.03,.021),.015),.025)
def unit(v): return v/np.linalg.norm(v)
def arm(n,s,elbow,wrist,d,up,side):
    sh=V(s*.56,.02,1.06); el,wr=V(*elbow),V(*wrist); d,up,side=map(lambda v:unit(V(*v)),(d,up,side))
    A=mesh('Arm'+n,lambda P:sm(sm(ell(P,sh,(.175,.17,.17)),cap(P,sh,el,.135,.105),.06),ell(P,sh*.52+el*.48+V(0,-.03,.0),(.14,.13,.14)),.08),np.minimum(sh,el)-.24,np.maximum(sh,el)+.24,.018,skincol,skin,root,tuple(sh),deci=.5)
    mid=sh*.42+el*.58; ax=unit(el-sh)
    def ring(P,c,ax,R,r):
        q=P-c; h=q@ax; rad=np.linalg.norm(q-h[...,None]*ax,axis=-1); return np.sqrt((rad-R)**2+(h/1.0)**2)-r
    mesh('Armlet'+n,lambda P:np.minimum(ring(P,mid,ax,.138,.02),np.minimum(ring(P,mid+ax*.045,ax,.134,.013),ring(P,mid-ax*.045,ax,.142,.013))),mid-.2,mid+.2,.010,None,gold,A,tuple(sh),deci=.3)
    lo=np.minimum(np.minimum(el,wr),wr+d*.45)-.16; hi=np.maximum(np.maximum(el,wr),wr+d*.45)+.16
    F=mesh('Fore'+n,lambda P:sm(sm(cap(P,el,wr,.107,.066),ell(P,el*.7+wr*.3,(.112,.112,.112)),.06),hand(P,wr,d,up,side),.03),lo,hi,.0115,skincol,skin,A,tuple(el),deci=.45)
    ax2=unit(wr-el); c=wr-ax2*.07
    mesh('Cuff'+n,lambda P:np.minimum(np.maximum(np.abs(np.linalg.norm((P-c)-((P-c)@ax2)[...,None]*ax2,axis=-1)-.088)-.011,np.abs((P-c)@ax2)-.07),np.minimum(ring(P,c+ax2*.07,ax2,.09,.019),ring(P,c-ax2*.07,ax2,.095,.019)))-.002,c-.2,c+.2,.0095,None,gold,F,tuple(el),deci=.35)
arm('L',1,(.86,-.08,.62),(1.02,-.42,.95),(.12,-.35,.93),(-.55,-.80,-.25),(-.80,.50,.30))      # offering hand, palm to the viewer
arm('R',-1,(-.92,.04,.60),(-.50,-.40,.52),(.88,-.30,.10),(0,.2,-1),(.05,-.35,.95))  # across the waist
o=bpy.data.objects
for ob in o: 
    if 'world' in ob: del ob['world']
if '--glb' in sys.argv:
    bpy.ops.export_scene.gltf(filepath='genie_raw.glb',export_format='GLB',export_yup=True,export_apply=True,export_vertex_color='MATERIAL',export_materials='EXPORT')
print('tris',sum(len(x.data.polygons) for x in o if x.type=='MESH'))
# preview
sc=bpy.context.scene;sc.render.engine='CYCLES';sc.view_settings.view_transform='Standard';sc.cycles.samples=40;sc.cycles.use_denoising=True;sc.render.resolution_x,sc.render.resolution_y=620,820
w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(*MID,1);w.node_tree.nodes['Background'].inputs[1].default_value=1.2
def light(loc,e,c,sz,t=(0,0,1)):
    l=bpy.data.lights.new('l','AREA');l.energy=e;l.color=c;l.size=sz;ob=bpy.data.objects.new('l',l);bpy.context.collection.objects.link(ob);ob.location=loc;ob.rotation_euler=(Vector(t)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
light((-3,-4,3.5),260,(1,.78,.5),2);light((3.5,-2,1),170,(.3,.55,1),2);light((2,3,3),420,(.6,.3,1),1.5);light((-2.5,2.5,2),260,(1,.5,.2),1.5)
def shot(name,loc,tgt,lens=50):
    c=bpy.data.cameras.new('c');c.lens=lens;co=bpy.data.objects.new('c',c);bpy.context.collection.objects.link(co);co.location=loc;co.rotation_euler=(Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y').to_euler();sc.camera=co;sc.render.filepath=name;bpy.ops.render.render(write_still=True)
import os
if '--still' in sys.argv:
    sc.render.film_transparent=True;sc.render.resolution_x,sc.render.resolution_y=820,1180;sc.cycles.samples=48
    shot(os.path.abspath('genie_still.png'),(.5,-9.2,1.15),(.04,0,.62),58);sys.exit()
shot(os.path.abspath('g_full.png'),(0,-8.2,1.1),(0,0,.35)); shot(os.path.abspath('g_face.png'),(.7,-4.2,1.9),(0,0,1.75),80)
