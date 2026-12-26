"""Original food renders for Twiggy Genie (Blender Cycles). Run: venv/bin/python food.py [names...]"""
import bpy, math, random, sys, os
from mathutils import Vector, Matrix, noise, Euler
W,HH,SPP=760,608,22
srgb=lambda h:tuple(((int(h[i:i+2],16)/255)**2.2) for i in(0,2,4))
R=random.Random(7)
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True); MATS.clear()
MATS={}
def mat(name,c='FFFFFF',r=.5,me=0,sss=0,coat=0,trans=0,em=0,bump=0,bs=12,c2=None,ns=6,ior=1.45):
    if name in MATS:return MATS[name]
    m=bpy.data.materials.new(name);m.use_nodes=True;N=m.node_tree.nodes;L=m.node_tree.links;b=next(x for x in N if x.type=='BSDF_PRINCIPLED');I=b.inputs
    I['Base Color'].default_value=(*srgb(c),1);I['Roughness'].default_value=r;I['Metallic'].default_value=me;I['IOR'].default_value=ior
    I['Subsurface Weight'].default_value=sss;I['Subsurface Radius'].default_value=(.12,.05,.03);I['Subsurface Scale'].default_value=.25
    I['Coat Weight'].default_value=coat;I['Coat Roughness'].default_value=.08;I['Transmission Weight'].default_value=trans
    if em:I['Emission Color'].default_value=(*srgb(c),1);I['Emission Strength'].default_value=em
    tc=N.new('ShaderNodeTexCoord')
    if c2:
        n=N.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=ns;n.inputs['Detail'].default_value=7;L.new(tc.outputs['Object'],n.inputs['Vector'])
        cr=N.new('ShaderNodeValToRGB');cr.color_ramp.elements[0].position=.36;cr.color_ramp.elements[1].position=.64;cr.color_ramp.elements[0].color=(*srgb(c),1);cr.color_ramp.elements[1].color=(*srgb(c2),1)
        L.new(n.outputs[0],cr.inputs[0]);L.new(cr.outputs[0],I['Base Color'])
    if bump:
        n=N.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=bs;n.inputs['Detail'].default_value=5;L.new(tc.outputs['Object'],n.inputs['Vector'])
        bp=N.new('ShaderNodeBump');bp.inputs['Strength'].default_value=bump;bp.inputs['Distance'].default_value=.05;L.new(n.outputs[0],bp.inputs['Height']);L.new(bp.outputs[0],I['Normal'])
    MATS[name]=m;return m
def link(o,m=None):
    bpy.context.collection.objects.link(o)
    if m:
        o.data.materials.clear();o.data.materials.append(m)
    return o
def pymesh(v,f,m,smooth=True,name='m'):
    me=bpy.data.meshes.new(name);me.from_pydata(v,[],f);me.update()
    for p in me.polygons:p.use_smooth=smooth
    return link(bpy.data.objects.new(name,me),m)
def lathe(prof,m,seg=72,loc=(0,0,0),wob=0):
    v,f=[],[]
    for i in range(seg):
        a=2*math.pi*i/seg
        for r,z in prof:
            k=1+wob*noise.noise((math.cos(a)*1.5,math.sin(a)*1.5,r));v.append((r*k*math.cos(a),r*k*math.sin(a),z))
    n=len(prof)
    for i in range(seg):
        for j in range(n-1):a,b=i*n+j,((i+1)%seg)*n+j;f.append((a,b,b+1,a+1))
    o=pymesh(v,f,m);o.location=loc;return o
def bowl(r,h,m,loc=(0,0,0),t=.05,foot=.45):
    p=[(0,.02),(r*foot,.0),(r*foot,.05)]
    for i in range(1,11):a=i/10;p.append((r*(foot+(1-foot)*math.sin(a*math.pi/2)),.05+h*(1-math.cos(a*math.pi/2))))
    p+=[(r+.035,h+.06),(r+.03,h+.085),(r-.01,h+.08)]
    for i in range(9,-1,-1):a=i/10;p.append((max(0,r*(foot+(1-foot)*math.sin(a*math.pi/2))-t),.05+t+(h-t)*(1-math.cos(a*math.pi/2))))
    p.append((0,.05+t));return lathe(p,m,loc=loc)
def surf(r,m,z,h=lambda x,y:0,n=90,loc=(0,0,0)):
    v,f=[(0,0,z+h(0,0))],[]
    rings=26
    for i in range(1,rings+1):
        for j in range(n):a=2*math.pi*j/n;x,y=r*i/rings*math.cos(a),r*i/rings*math.sin(a);v.append((x,y,z+h(x,y)))
    for j in range(n):f.append((0,1+j,1+(j+1)%n))
    for i in range(rings-1):
        for j in range(n):a=1+i*n+j;b=1+i*n+(j+1)%n;f.append((a,a+n,b+n,b))
    o=pymesh(v,f,m);o.location=loc;return o
BASE={}
def ico(sub=3):
    k=f'ico{sub}'
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub,radius=1);o=bpy.context.object;me=o.data;bpy.data.objects.remove(o)
    for p in me.polygons:p.use_smooth=True
    return me
def blob(loc,s,m,d=.25,f=1.6,rot=None,sub=4,seed=None):
    me=ico(sub);off=Vector((R.random()*50,R.random()*50,R.random()*50))
    for v in me.vertices:v.co*=1+d*noise.fractal(v.co*f+off,.9,2,3)
    o=link(bpy.data.objects.new('b',me),m);o.location=loc;o.scale=s if isinstance(s,tuple) else (s,)*3;o.rotation_euler=rot or (R.random()*6,R.random()*6,R.random()*6);return o
def block(loc,s,m,rot=None,bev=.12,d=.03):
    bpy.ops.mesh.primitive_cube_add(size=2);o=bpy.context.object;b=o.modifiers.new('b','BEVEL');b.width=bev;b.segments=4;u=o.modifiers.new('u','SUBSURF');u.levels=u.render_levels=1;u.subdivision_type='SIMPLE'
    dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(o.evaluated_get(dg));bpy.data.objects.remove(o);off=Vector((R.random()*9,)*3)
    for v in me.vertices:v.co+=v.co.normalized()*d*noise.noise(v.co*2.2+off)
    for p in me.polygons:p.use_smooth=True
    o=link(bpy.data.objects.new('c',me),m);o.location=loc;o.scale=s;o.rotation_euler=rot or (R.uniform(-.3,.3),R.uniform(-.3,.3),R.random()*3);return o
def tube(pts,r,m,cyc=False,taper=None):
    c=bpy.data.curves.new('t','CURVE');c.dimensions='3D';c.bevel_depth=r;c.bevel_resolution=3;c.resolution_u=8;s=c.splines.new('NURBS');s.points.add(len(pts)-1);s.use_endpoint_u=not cyc;s.use_cyclic_u=cyc;s.order_u=4
    for i,p in enumerate(pts):s.points[i].co=(*p,1);s.points[i].radius=taper(i/(len(pts)-1)) if taper else 1
    c.use_fill_caps=True;return link(bpy.data.objects.new('t',c),m)
def leaf(loc,L,w,m,rot,curl=.35):
    v,f=[],[];n=10
    for i in range(n+1):
        t=i/n;ww=w*math.sin(math.pi*t**.8)**.9+.002
        for j in(-1,-.5,0,.5,1):v.append((L*(t-.5),j*ww,curl*L*(t-.5)**2*-1.2+abs(j)*ww*.35+.012*math.sin(t*22)*abs(j)))
    for i in range(n):
        for j in range(4):a=i*5+j;f.append((a,a+1,a+6,a+5))
    o=pymesh(v,f,m);o.location=loc;o.rotation_euler=rot;return o
def herbs(n,r,zf,m='4E8F2F',L=.16,w=.045):
    g=mat('herb'+m,m,.45,sss=.15,c2='2F6B22',ns=9)
    for _ in range(n):a=R.random()*6.3;q=r*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);leaf((x,y,zf(x,y)+.03),L*R.uniform(.7,1.2),w*R.uniform(.8,1.3),g,(R.uniform(-.4,.4),R.uniform(-.5,.3),R.random()*6.3))
def grains(n,r,zf,mats,L=.062,w=.0135,loc=(0,0),lift=.0):
    ms=[]
    for m in mats:
        me=ico(2)
        for v in me.vertices:v.co=Vector((v.co.x*L*(1-.12*v.co.z),v.co.y*w*1.05,v.co.z*w+.10*L*v.co.x**2*.5))
        me.materials.append(m);ms.append(me)
    wt=[7,2,1][:len(ms)]
    for _ in range(n):
        a=R.random()*6.3;q=r*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);o=bpy.data.objects.new('g',R.choices(ms,wt)[0]);bpy.context.collection.objects.link(o)
        o.location=(x+loc[0],y+loc[1],zf(x,y)+R.uniform(-.012,.022)+lift);o.rotation_euler=(R.random()*6,R.gauss(0,.38),R.random()*6.3);o.scale=(R.uniform(.8,1.15),)*3
def onions(n,r,zf):
    m=mat('onion','6B2A0C',.38,sss=.1,c2='A85418',ns=5)
    for _ in range(n):
        a=R.random()*6.3;q=r*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);z=zf(x,y)+.03;b=R.random()*6.3;p=[]
        for i in range(5):b+=R.uniform(.2,.9);x+=.045*math.cos(b);y+=.045*math.sin(b);p.append((x,y,z+R.uniform(-.005,.03)))
        tube(p,.0095,m)
brass=lambda:mat('brass','D8942F',.22,1,bump=.16,bs=9)
steel=lambda:mat('steel','D9D4DE',.16,1)
slate=lambda:mat('slate','1B1530',.38,coat=.5,bump=.08,bs=30)
bananaleaf=lambda:mat('bleaf','3E8A2C',.3,coat=.35,c2='5DA53A',ns=2)
def big_leaf():
    v,f=[],[];n,k=40,12
    for i in range(n+1):
        t=i/n;w=1.02*(math.sin(math.pi*min(1,.06+t*.92))**.45)
        for j in range(k+1):u=j/k*2-1;v.append((3.0*(t-.5),u*w,.035+.05*abs(u)**2+.010*math.cos(t*150)*min(1,abs(u)*4)-.02*(abs(u)<.05)))
    for i in range(n):
        for j in range(k):a=i*(k+1)+j;f.append((a,a+1,a+k+2,a+k+1))
    o=pymesh(v,f,bananaleaf());o.rotation_euler=(0,0,.25);return o
def katori(loc,c,c2=None,r=.27,m=None,seeds=None,rough=.12):
    bowl(r,.2,m or steel(),loc,t=.025,foot=.6);ln=noise
    surf(r*.93,mat('k'+c+str(c2),c,rough,sss=.15,coat=.5,c2=c2,ns=9,bump=.25,bs=14),loc[2]+.185,lambda x,y:.02*(1-(x*x+y*y)/(r*r))+.008*noise.noise((x*9,y*9,1)),loc=(loc[0],loc[1],0))
    if seeds:
        for _ in range(14):a=R.random()*6.3;q=r*.75*R.random()**.5;blob((loc[0]+q*math.cos(a),loc[1]+q*math.sin(a),loc[2]+.215),.012,mat('sd'+seeds,seeds,.4),d=.1,sub=2)
def plate(r,m,loc=(0,0,0),rim=.10):return lathe([(0,.03),(r*.72,.03),(r*.80,.045),(r*.97,rim),(r,rim+.012),(r+.01,rim),(r*.8,.005),(0,0)],m,loc=loc)
def lemon(loc,rot,s=.17):
    v=[(0,0,0)];f=[];n=20;me=[]
    for i in range(n+1):
        for j in range(9):th=math.pi*(j/8);ph=-.75+1.5*i/n;v.append((s*1.15*math.cos(th),s*math.sin(th)*math.sin(ph),s*math.sin(th)*math.cos(ph)))
    for i in range(n):
        for j in range(8):a=1+i*9+j;f.append((a,a+1,a+10,a+9))
    o=pymesh(v,f,mat('peel','F2C21A',.35,sss=.2,bump=.12,bs=60));o.location=loc;o.rotation_euler=rot
    for i in(0,n):
        g=pymesh([(0,0,0)]+v[1+i*9:1+i*9+9],[(0,k,k+1) for k in range(1,9)],mat('pulp','F7DB57',.2,sss=.5,coat=.6,c2='FFF1A8',ns=20));g.location=loc;g.rotation_euler=rot

# ---------------------------------------------------------------- dishes
def rice_top(r,z,h):return lambda x,y:z+h*max(0,1-(x*x+y*y)/(r*r))**.7+.03*noise.noise((x*3,y*3,2))
def biryani():
    bowl(1.0,.52,brass());z=rice_top(1.0,.44,.42);surf(.95,mat('ru','E9C98A',.7),0,lambda x,y:z(x,y)-.03)
    grains(5200,.95,z,[mat('r1','FBF1DC',.42,sss=.35),mat('r2','F6A81C',.4,sss=.3),mat('r3','E4631A',.4,sss=.3)])
    ch=mat('chk','7E2208',.28,sss=.12,coat=.55,c2='C65A16',ns=4,bump=.5,bs=9)
    for x,y,s in[(-.36,-.22,.25),(.30,-.36,.24),(.46,.14,.22),(-.05,.12,.27),(-.48,.26,.21),(.1,.52,.2)]:blob((x,y,z(x,y)+.05),(s*1.15,s*.85,s*.72),ch,.35,1.4,rot=(R.uniform(-.4,.4),R.uniform(-.4,.4),R.random()*6))
    onions(85,.8,z);herbs(22,.75,z,L=.2,w=.06)
    st=mat('anise','4A2008',.45)
    for i in range(8):a=i*math.pi/4;blob((-.12+.07*math.cos(a),-.55+.07*math.sin(a),z(-.12,-.55)+.05),(.05,.022,.02),st,.1,rot=(0,0,a),sub=2)
def curry(g1='C2410F',g2='E8761E',cubes=True,dark=False):
    bowl(1.0,.5,brass());h=lambda x,y:.49+.035*noise.noise((x*2.2,y*2.2,3))+.012*noise.noise((x*8,y*8,1))
    surf(.97,mat('gravy',g1,.13,sss=.2,coat=.8,c2=g2,ns=3.2,bump=.3,bs=16),0,h)
    pn=mat('paneer','FCE9C4',.42,sss=.5,c2='F2B95E',ns=2.5,bump=.15,bs=16)
    for x,y in[(-.42,-.12),(.02,-.42),(.44,-.18),(-.12,.18),(.36,.34),(-.5,.38),(.04,.62)]:block((x,y,h(x,y)+.05),(.15,.15,.12),pn)
    cr=mat('cream','FFF6E2',.2,sss=.5,coat=.5);p=[(.62*math.exp(-i*.055)*math.cos(i*.42+.4)*.95,.62*math.exp(-i*.055)*math.sin(i*.42+.4)-.05,.535) for i in range(38)];tube(p,.017,cr,taper=lambda t:1-.7*t)
    herbs(20,.72,lambda x,y:h(x,y)+.04,L=.17,w=.055);ck=mat('chil','B80F0A',.2,coat=.7)
    for k in range(5):a=R.random()*6;q=.5;blob((q*math.cos(a),q*math.sin(a),.55),(.05,.02,.02),ck,.1,sub=2)
def dosa():
    big_leaf();v,f=[],[];n,k=70,40
    for i in range(n+1):
        t=i/n;L=2.35
        for j in range(k+1):
            u=j/k;a=-2.2+u*7.4;r=.27*(1-.42*t)+.035*u+.012*noise.noise((t*9,a*2,1));x=(t-.5)*L+.05*noise.noise((u*5,t,5))*(t<.02 or t>.98);v.append((x,r*math.cos(a),.31+r*math.sin(a)*.92))
    for i in range(n):
        for j in range(k):a=i*(k+1)+j;f.append((a,a+1,a+k+2,a+k+1))
    d=pymesh(v,f,mat('dosa','F0B155',.42,sss=.2,coat=.25,c2='A34E10',ns=2.6,bump=.4,bs=26));s=d.modifiers.new('s','SOLIDIFY');s.thickness=.014;d.rotation_euler=(0,0,.38);d.location=(-.05,.12,-.02)
    ptm=mat('aloo','EFBF3C',.5,sss=.3,c2='D98F1C',ns=6)
    for _ in range(26):t=R.uniform(-1.32,-1.12);b=R.uniform(-.17,.17);c,s_=math.cos(.38),math.sin(.38);blob((t*c-b*s_-.05,t*s_+b*c+.12,.27+R.uniform(-.14,.12)),R.uniform(.05,.08),ptm,.3,sub=3)
    katori((.35,-.66,.05),'F4F1DF','DDE5C2',seeds='3A1C08');katori((.95,-.42,.05),'C4260B','E9581B',seeds='7A1404');katori((-.28,-.74,.05),'C76A12','E8991F',seeds='F2D88A')
    herbs(6,.12,lambda x,y:.24);
def tandoor():
    plate(1.35,slate());pn=mat('tik','E8801C',.4,sss=.25,coat=.3,c2='8E2A08',ns=3,bump=.4,bs=14);pg=mat('pep','2F8A26',.22,coat=.7,c2='57A92F',ns=3);pr=mat('pepr','C8170E',.2,coat=.8);on=mat('oni','E9C6DA',.25,sss=.5,coat=.5,c2='B1477F',ns=3);sk=mat('wood','A8733C',.6)
    for row,y in enumerate((-.42,.08,.56)):
        tube([(-1.35,y-.05,.24),(0,y,.24),(1.35,y+.05,.24)],.016,sk);x=-.86
        for i in range(8):
            if i%2==0:block((x,y,.25),(.155,.165,.145),pn,rot=(R.uniform(-.35,.35),0,R.uniform(-.1,.1)));x+=.235
            else:block((x-.02,y,.25),(.035,.165,.15),[pg,on,pr][(i//2+row)%3],rot=(R.uniform(-.5,.5),R.uniform(-.1,.1),0),bev=.3);x+=.205
    lemon((.98,-.72,.10),(.5,0,.5));lemon((.72,-.86,.10),(.4,0,-.5));herbs(14,.25,lambda x,y:.1);
    for _ in range(12):herbs(1,1.0,lambda x,y:.36)
def noodles(c='EDB95A',c2='D08A2C',sauce=None,bowlm=None):
    bowl(1.0,.5,bowlm or slate());m=mat('nood',c,.24,sss=.25,coat=.5,c2=c2,ns=2)
    z=lambda x,y:.40+.36*max(0,1-(x*x+y*y))**.6;surf(.93,m,0,lambda x,y:z(x,y)-.05)
    for _ in range(170):
        a=R.random()*6.3;q=.8*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);b=R.random()*6.3;p=[];cv=R.uniform(-.9,.9)
        for i in range(12):
            b+=cv*.5+R.uniform(-.25,.25);x+=.12*math.cos(b);y+=.12*math.sin(b);d=math.hypot(x,y)
            if d>.86:x*=.86/d;y*=.86/d;b+=1.2
            p.append((x,y,z(x,y)+R.uniform(-.03,.06)))
        tube(p,.021,m)
    vz=[mat('car','EE6A12',.25,coat=.6),mat('cap','2E8F2C',.22,coat=.7),mat('cab','E8E6C6',.3,sss=.5),mat('rch','C4140C',.2,coat=.7)]
    if not sauce:
        for i in range(60):
            a=R.random()*6.3;q=.75*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);b=R.random()*6.3;tube([(x+k*.075*math.cos(b+k*.2),y+k*.075*math.sin(b+k*.2),z(x,y)+.07+.02*math.sin(k)) for k in range(4)],.021,vz[i%4])
        ck=mat('chop','3A0F12',.25,coat=.7);[tube([(-.2+d,1.5,.95),(.2+d*1.5,-.75+d,.78)],.026,ck,taper=lambda t:1.2-.5*t) for d in(0,.12)]
    else:
        surf(.5,mat('sau',sauce,.18,coat=.7,c2='E4531B',ns=5,bump=.5,bs=14),0,lambda x,y:z(x,y)+.07-(x*x+y*y)*.5+.05*noise.noise((x*6,y*6,1)))
        ch=mat('parm','FBEBB8',.5,sss=.4)
        for _ in range(60):a=R.random()*6.3;q=.5*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);block((x,y,z(x,y)+.13),(.03,.009,.005),ch)
    herbs(10 if sauce else 16,.5,lambda x,y:z(x,y)+.1,L=.24 if sauce else .14,w=.09 if sauce else .03)
def chaat():
    plate(1.35,brass());pu=mat('puri','E9A440',.4,sss=.25,coat=.3,c2='B9661A',ns=3,bump=.25,bs=14);fl=mat('fill','E9BE55',.55,sss=.2,c2='7A3E12',ns=8);yo=mat('yog','FFFAEE',.18,sss=.5,coat=.5);tm=mat('tam','4A1206',.12,coat=.9);gc=mat('gch','3E8C22',.2,coat=.6);sv=mat('sev','F4B62A',.45);po=mat('pom','B80E2A',.12,coat=.9,sss=.3)
    for i in range(7):
        a=i*math.pi*2/6;x,y=(0,0) if i==6 else(.72*math.cos(a),.72*math.sin(a));z=.05
        p=[(0,0)]+[(.30*math.sin(t*2.35/12),.27*(1-math.cos(t*2.35/12))) for t in range(1,13)];o=lathe(p,pu,40,(x,y,z),wob=.06);s=o.modifiers.new('s','SOLIDIFY');s.thickness=.014
        surf(.2,fl,.40,lambda u,v:.05*noise.noise((u*12,v*12,i)),loc=(x,y,0));surf(.17,yo,.44,lambda u,v:.03*(1-(u*u+v*v)/.03),loc=(x,y,0),n=30)
        tube([(x-.15+.03*k,y+.09*math.sin(k*1.9),.485) for k in range(11)],.012,tm);tube([(x+.09*math.sin(k*1.7),y-.14+.03*k,.488) for k in range(10)],.010,gc)
        for _ in range(26):b=R.random()*6.3;u,v=x+R.gauss(0,.08),y+R.gauss(0,.08);tube([(u,v,.50+R.random()*.05),(u+.05*math.cos(b),v+.05*math.sin(b),.51+R.random()*.05)],.0065,sv)
        for _ in range(4):blob((x+R.gauss(0,.09),y+R.gauss(0,.09),.53),.024,po,.1,sub=2)
    herbs(16,1.0,lambda x,y:.5)
def dessert():
    bowl(.95,.42,steel());surf(.9,mat('syr','D98A1E',.04,trans=.6,coat=1,c2='B8620F',ns=2,ior=1.4),.33);gj=mat('gj','6A2408',.16,sss=.2,coat=.9,c2='97400F',ns=4,bump=.1,bs=30)
    for x,y,z in[(-.36,-.24,.42),(.36,-.28,.42),(.02,.34,.42),(.0,-.02,.80)]:blob((x,y,z),.31,gj,.035,1.2)
    ps=mat('pis','8DB13F',.5,sss=.2,c2='5E8A2A',ns=6);sf=mat('saf','D1260A',.4)
    for _ in range(46):
        a=R.random()*6.3;q=.42*R.random()**.5;x,y=q*math.cos(a)*.9,q*math.sin(a)*.9-.03;z=max([zz+math.sqrt(max(0,.31**2-(x-xx)**2-(y-yy)**2)) for xx,yy,zz in[(-.36,-.24,.42),(.36,-.28,.42),(.02,.34,.42),(0,-.02,.80)]]+[.35]);block((x,y,z+.01),(.035,.012,.007),ps)
    for _ in range(16):x,y=R.gauss(-.04,.05),R.gauss(-.03,.05);tube([(x,y,1.115),(x+.05,y+.03,1.112),(x+.08,y-.01,1.105)],.004,sf)
def pizza():
    bd=mat('board','6B3A1C',.5,coat=.2,c2='8F552B',ns=2,bump=.1);lathe([(0,.0),(1.5,0),(1.52,.03),(1.5,.06),(0,.06)],bd)
    cr=mat('crust','D98E3A',.55,sss=.15,c2='6E3410',ns=3.4,bump=.5,bs=10);lathe([(0,.07),(1.12,.07),(1.25,.10),(1.29,.18),(1.22,.255),(1.10,.23),(1.02,.15),(0,.13)],cr,96,wob=.05)
    surf(1.07,mat('chz','F7D27A',.24,sss=.35,coat=.4,c2='D4430F',ns=2.6,bump=.6,bs=6),.165,lambda x,y:.03*noise.noise((x*4,y*4,1)))
    mz=mat('mz','FFF3D6',.25,sss=.5,coat=.4,c2='F6CF82',ns=3);to=mat('tomt','C81E0C',.14,sss=.2,coat=.9,c2='E8481C',ns=5)
    for i in range(9):a=i*.7;q=.35+.55*((i*37%10)/10);blob((q*math.cos(a),q*math.sin(a),.18),(.2,.17,.035),mz,.3,1.2,rot=(0,0,a))
    for i in range(8):a=i*.8+.4;q=.3+.6*((i*53%10)/10);blob((q*math.cos(a),q*math.sin(a),.2),(.13,.13,.045),to,.08,rot=(0,0,a))
    herbs(15,.95,lambda x,y:.23,L=.3,w=.11)
def thali():
    plate(1.45,brass(),rim=.13);b=brass()
    for i,(c,c2) in enumerate([('C2410F','E8761E'),('E7A91D','F2C445'),('3F6B1E','6C9A34'),('FBF6E6','EFE6C8'),('6A2408','97400F')]):a=.35+i*.62;katori((1.0*math.cos(a),1.0*math.sin(a),.03),c,c2,r=.29,m=b,seeds=['FCE9C4','C4140C','D9A21C','4E8F2F','8DB13F'][i])
    z=lambda x,y:.06+.34*max(0,1-(x*x+y*y)/.2)**.7;surf(.44,mat('ru','E9DDC0',.7),0,lambda x,y:z(x,y)-.02,loc=(-.12,-.12,0));grains(1700,.43,z,[mat('r1','FBF1DC',.42,sss=.35),mat('r2','F6A81C',.4,sss=.3)],loc=(-.12,-.12))
    ro=mat('roti','E3B06A',.6,sss=.2,c2='8A4A18',ns=4,bump=.3)
    for k in range(3):o=lathe([(0,.0),(.40,.0),(.43,.012),(.40,.024),(0,.026)],ro,48,(.55+.05*k,-.62-.03*k,.05+.045*k),wob=.08);o.rotation_euler=(.03,-.03*k,k)
    lemon((-.9,-.62,.08),(.5,0,.8),.13);herbs(8,.25,lambda x,y:.42)
def beverage():
    gl=mat('glass','FFFFFF',.03,trans=1,ior=1.12);ch=mat('chai','B8602A',.3,sss=.35,coat=1,c2='CC7E40',ns=2);fo=mat('foam','E2AE78',.5,sss=.4,c2='F6D9B0',ns=14,bump=.4,bs=30)
    tray=plate(1.15,brass())
    for x,y in[(-.38,-.12),(.42,.22)]:
        lathe([(0,.10),(.225,.10),(.243,.13),(.25,.4),(.288,.78),(0,.78)],ch,48,(x,y,0));lathe([(0,.035),(.235,.035),(.245,.06),(.24,.10),(0,.10)],gl,48,(x,y,0));lathe([(.289,.775),(.306,.95),(.298,.955),(.281,.785)],gl,48,(x,y,0));surf(.283,fo,.79,lambda u,v:.012*noise.noise((u*20,v*20,1)),loc=(x,y,0))
    ci=mat('cin','7A3812',.6,c2='9C5420',ns=5);[tube([(-.1,-.72+k*.09,.10),(.62,-.52+k*.09,.10)],.045,ci) for k in(0,1)]
    cd=mat('card','8FA85A',.6,bump=.3);[blob((-.55+.13*k,-.62+.05*(k%2),.09),(.075,.035,.035),cd,.06,sub=3,rot=(0,0,k)) for k in range(4)]
    st=mat('anise','4A2008',.45)
    for i in range(8):a=i*math.pi/4;blob((.82+.09*math.cos(a),-.3+.09*math.sin(a),.08),(.07,.028,.022),st,.1,rot=(0,0,a),sub=2)
def roll():
    plate(1.35,slate());pa=mat('para','E2A856',.45,sss=.15,coat=.25,c2='93501A',ns=3.2,bump=.35,bs=12);pp=mat('paper','F4E9D5',.8,bump=.2,bs=5)
    fm=[mat('f1','E8801C',.35,coat=.4,c2='A8330C',ns=4),mat('f2','B1477F',.25,sss=.3,coat=.5),mat('cap','2E8F2C',.22,coat=.7),mat('f4','FFF3DC',.3,sss=.5)]
    for k,(x,y,an) in enumerate([(-.1,-.32,.35),(.05,.32,.28)]):
        M=Matrix.Translation((x,y,.30))@Matrix.Rotation(an,4,'Z')
        v,f=[],[]
        for i in range(41):
            for j in range(37):u=j/36;a=-1+u*7.9;r=.235+.022*u+.008*noise.noise((i*.3,a,k));v.append(M@Vector(((i/40-.5)*1.7,r*math.cos(a),r*math.sin(a))))
        for i in range(40):
            for j in range(36):a=i*37+j;f.append((a,a+1,a+38,a+37))
        o=pymesh(v,f,pa);s=o.modifiers.new('s','SOLIDIFY');s.thickness=.02
        v,f=[],[]
        for i in range(21):
            for j in range(41):a=j/40*2*math.pi;r=.285+.01*noise.noise((i*.5,a*2,k+9));v.append(M@Vector((.05+i/20*.86,r*math.cos(a),r*math.sin(a))))
        for i in range(20):
            for j in range(40):a=i*41+j;f.append((a,a+1,a+42,a+41))
        pymesh(v,f,pp)
        for _ in range(42):a=R.random()*6.3;q=.2*R.random()**.5;b=M@Vector((-.86+R.uniform(-.04,.08),q*math.cos(a),q*math.sin(a)));blob(b,R.uniform(.045,.075),R.choice(fm),.25,sub=3)
        for _ in range(5):b=M@Vector((-.92,R.uniform(-.13,.13),R.uniform(-.1,.15)));leaf(b,.16,.05,mat('herb4E8F2F','4E8F2F',.45,sss=.15),(R.random()*6,R.random()*6,R.random()*6))
    lemon((-.75,-.88,.1),(.5,0,.4));onr=mat('oni','E9C6DA',.25,sss=.5,coat=.5,c2='B1477F',ns=3)
    for k in range(5):bpy.ops.mesh.primitive_torus_add(major_radius=.12-.012*k,minor_radius=.014,location=(.72+.1*k,-.85+.06*(k%2),.075+.02*k),rotation=(R.uniform(-.2,.2),R.uniform(-.3,.3),0));o=bpy.context.object;o.data.materials.append(onr);[setattr(p,'use_smooth',True) for p in o.data.polygons]
def ricebowl():
    bowl(1.0,.5,mat('teal','0A5F86',.25,coat=.8,c2='087EAB',ns=3));z=rice_top(1.0,.42,.34);surf(.95,mat('ru','EDBB3C',.7),0,lambda x,y:z(x,y)-.03)
    grains(4800,.95,z,[mat('y1','F6CB3D',.42,sss=.35),mat('y2','F9DE7C',.4,sss=.3),mat('y3','E9A41C',.4)])
    pn=mat('pnut','C98444',.4,c2='9A5520',ns=5);rc=mat('rch','B0120A',.18,coat=.8);ck=mat('cash','F2D9A6',.4,sss=.4,c2='D9A25A',ns=3)
    for _ in range(38):a=R.random()*6.3;q=.75*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);blob((x,y,z(x,y)+.03),(.05,.034,.034),pn,.06,sub=3)
    for k in range(9):a=k*.75;q=.5;x,y=q*math.cos(a),q*math.sin(a);tube([(x+.09*math.cos(t*.5+k),y+.09*math.sin(t*.5+k),z(x,y)+.05) for t in range(5)],.032,ck,taper=lambda t:.55+.9*math.sin(math.pi*t))
    for x,y,a in[(-.25,-.2,.6),(.3,.05,2.2),(.0,.4,1.2)]:tube([(x+.13*t*math.cos(a+t*.12),y+.13*t*math.sin(a+t*.12),z(x,y)+.06+.02*math.sin(t)) for t in range(5)],.035,rc,taper=lambda t:1.1-.95*t)
    herbs(26,.75,lambda x,y:z(x,y)+.02,'2F7A2A',.24,.06)
def seafood():
    plate(1.35,mat('ivp','F4E9D5',.2,coat=.8));surf(.98,mat('msl','9E1E06',.2,sss=.1,coat=.7,c2='D4511A',ns=4,bump=.7,bs=9),.055,lambda x,y:.035*noise.noise((x*4,y*4,2))+.03)
    pm=mat('prawn','DE3F12',.26,sss=.12,coat=.6,c2='F08648',ns=3.5,bump=.2,bs=20);tl=mat('ptail','C4260B',.25,coat=.6)
    for k in range(8):
        a=k*math.pi*2/7;x,y=(0.02,0) if k==7 else(.62*math.cos(a),.62*math.sin(a));th=a+R.uniform(-.4,.4);n=60;v,f=[],[]
        for i in range(n+1):
            t=i/n;b=-.4+t*4.3;rr=.235-.05*t;c=Vector((rr*math.cos(b),rr*math.sin(b),.17+.05*math.sin(b)));nn=Vector((math.cos(b),math.sin(b),0));w=(.115*(1-t)**.65+.022)*(1+.10*abs(math.sin(t*22)))
            for j in range(16):q=j/16*6.283;v.append(c+nn*w*math.cos(q)+Vector((0,0,1))*w*math.sin(q)*.95)
        for i in range(n):
            for j in range(16):p,q=i*16+j,i*16+(j+1)%16;f.append((p,q,q+16,p+16))
        f.append(tuple(range(15,-1,-1)))
        o=pymesh(v,f,pm);o.location=(x,y,.02);o.rotation_euler=(R.uniform(-.15,.15),R.uniform(-.15,.15),th);e=v[-8]
        for s in(-.35,.05,.4):l=leaf((0,0,0),.17,.042,tl,(0,0,0));l.parent=o;l.location=e+Vector((.03,-.06,0));l.rotation_euler=(.3,.1,-1.0+s*1.4)
    lemon((.95,-.82,.1),(.5,0,.6));lemon((-1.02,-.72,.1),(.5,0,-.7));herbs(26,.85,lambda x,y:.28,'2F7A2A',.2,.05)
def bread():
    bk=lathe([(0,.02),(.95,.02),(1.22,.22),(1.28,.30),(1.24,.31),(1.18,.23),(.93,.05),(0,.05)],mat('bask','8A5320',.7,c2='B87A38',ns=8,bump=.8,bs=30));na=mat('naan','F2CF98',.5,sss=.3,coat=.2,c2='9A5520',ns=2.3,bump=.35,bs=8)
    for k in range(5):
        v,f=[],[];n=34;ox=R.random()*20
        for i in range(n+1):
            for j in range(n+1):u,w=i/n*2-1,j/n*2-1;x=u*math.sqrt(1-w*w/2);y=w*math.sqrt(1-u*u/2);r=min(1,math.hypot(x,y));e=1+.20*x;v.append((x*.92,y*.62*e,.10*(1-r**5)*(.55+.9*max(0,noise.noise((x*2.6+ox,y*2.6,1))))+.05*(r>.86)))
        for i in range(n):
            for j in range(n):a=i*(n+1)+j;f.append((a,a+n+1,a+n+2,a+1))
        o=pymesh(v,f,na);s=o.modifiers.new('s','SOLIDIFY');s.thickness=.045;o.location=(R.uniform(-.1,.1),-.12+.10*k,.13+.115*k);o.rotation_euler=(.10+.05*k,R.uniform(-.08,.08),R.uniform(-.35,.45))
    block((-.05,.22,.79),(.12,.12,.05),mat('butter','FFE48A',.2,sss=.6,coat=.6),rot=(.3,0,.5));herbs(26,.5,lambda x,y:.70+.12*y,L=.09,w=.028)
def soup():
    bowl(1.0,.5,slate());h=lambda x,y:.5+.008*noise.noise((x*5,y*5,3));surf(.97,mat('sp','7A2C08',.06,sss=.1,coat=1,c2='B34C10',ns=2.4),0,h)
    vz=[mat('car','EE6A12',.25,coat=.6),mat('cap','4E9A2C',.22,coat=.7),mat('mush','E3C9A2',.35,sss=.4),mat('tofu','FFF6E2',.35,sss=.5)]
    for i in range(46):a=R.random()*6.3;q=.8*R.random()**.5;block((q*math.cos(a),q*math.sin(a),.51),(R.uniform(.03,.07),R.uniform(.02,.045),.025),vz[i%4])
    oil=mat('oil','F08A1C',.03,coat=1)
    for _ in range(40):a=R.random()*6.3;q=.88*R.random()**.5;blob((q*math.cos(a),q*math.sin(a),.507),(R.uniform(.01,.03),)*2+(.004,),oil,0,sub=2,rot=(0,0,0))
    sp=mat('spr','5FA832',.3,sss=.2)
    for _ in range(26):x,y=R.gauss(0,.2),R.gauss(0,.2);bpy.ops.mesh.primitive_torus_add(major_radius=.034,minor_radius=.010,location=(x,y,.535),rotation=(R.uniform(-.4,.4),R.uniform(-.4,.4),0),major_segments=18,minor_segments=6);bpy.context.object.data.materials.append(sp)
def salad():
    bowl(1.0,.5,mat('ivb','F4E9D5',.2,coat=.8));z=lambda x,y:.42+.30*max(0,1-(x*x+y*y))**.6
    gs=[mat('l1','6DAE34',.35,sss=.3,coat=.3,c2='A5CF5A',ns=3),mat('l2','2F7A2A',.35,sss=.2,coat=.3),mat('l3','6B1F4A',.35,sss=.2,coat=.3,c2='3F7A2A',ns=3)]
    for _ in range(120):a=R.random()*6.3;q=.88*R.random()**.5;x,y=q*math.cos(a),q*math.sin(a);leaf((x,y,z(x,y)+R.uniform(-.05,.08)),R.uniform(.3,.5),R.uniform(.09,.16),R.choice(gs),(R.uniform(-.6,.6),R.uniform(-.7,.5),R.random()*6.3),.9)
    to=mat('ct','D3200E',.1,sss=.2,coat=1);cu=mat('cuc','D3E8A0',.2,sss=.5,coat=.5,c2='EEF6CE',ns=6);cs=mat('cus','2F6B22',.3,coat=.5);pn=mat('tofu','F6E2B4',.4,sss=.5,c2='D99A4A',ns=2.5)
    for k in range(9):a=k*.72;q=.3+.4*((k*37%10)/10);x,y=q*math.cos(a),q*math.sin(a);blob((x,y,z(x,y)+.13),.105,to,.02)
    for k in range(8):
        a=k*.8+.3;q=.55;x,y=q*math.cos(a),q*math.sin(a);rt=(R.uniform(-.6,.6),R.uniform(-.6,.6),0)
        for r,h,m in((.135,.018,cu),(.145,.0165,cs)):bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=h*2,location=(x,y,z(x,y)+.14),rotation=rt,vertices=40);bpy.context.object.data.materials.append(m)
    for k in range(8):a=k*.9;q=.45*((k*7%10)/10+.2);x,y=q*math.cos(a),q*math.sin(a);block((x,y,z(x,y)+.17),(.09,.09,.07),pn)
def starter():
    plate(1.3,brass());fr=mat('fry','9E2408',.34,sss=.12,coat=.35,c2='E0641A',ns=5,bump=.9,bs=11)
    for k in range(20):
        a=k*2.4;q=.18*math.sqrt(k);zz=.16+max(0,.42-q*.6);blob((q*math.cos(a),q*math.sin(a),zz),(R.uniform(.17,.23),R.uniform(.14,.18),R.uniform(.12,.16)),fr,.55,2.1)
    herbs(34,.75,lambda x,y:.62-.4*math.hypot(x,y),'2F7A2A',.24,.06);rc=mat('gch','3E8C22',.2,coat=.7)
    for k in range(5):a=k*1.3;x,y=.5*math.cos(a),.5*math.sin(a);tube([(x+.09*t*math.cos(a+1),y+.09*t*math.sin(a+1),.42) for t in range(4)],.026,rc,taper=lambda t:1-.8*t)
    lemon((.9,-.75,.1),(.5,0,.6));onr=mat('oni','E9C6DA',.25,sss=.5,coat=.5,c2='B1477F',ns=3)
    for k in range(5):bpy.ops.mesh.primitive_torus_add(major_radius=.13-.012*k,minor_radius=.015,location=(-.82+.09*k,-.78+.05*(k%2),.085+.02*k),rotation=(R.uniform(-.2,.2),R.uniform(-.3,.3),0));o=bpy.context.object;o.data.materials.append(onr);[setattr(p,'use_smooth',True) for p in o.data.polygons]
def pasta():noodles('F4D08A','EDB95A',sauce='B8240A',bowlm=mat('ivb','F4E9D5',.2,coat=.8))
D=dict(biryani=(biryani,1),curry=(curry,1),dosa=(dosa,1.32),tandoor=(tandoor,1.28),noodles=(noodles,1.05),chaat=(chaat,1.24),dessert=(dessert,1.0),pizza=(pizza,1.36),thali=(thali,1.36),beverage=(beverage,1.12),roll=(roll,1.24),ricebowl=(ricebowl,1),seafood=(seafood,1.24),bread=(bread,1.18),soup=(soup,1),salad=(salad,1.05),starter=(starter,1.2),pasta=(pasta,1.0))

def stage(scale,alpha):
    sc=bpy.context.scene;sc.render.engine='CYCLES';c=sc.cycles;c.samples=SPP;c.use_denoising=True;c.max_bounces=5;c.transmission_bounces=6;c.caustics_reflective=c.caustics_refractive=False;c.adaptive_threshold=.06
    sc.render.resolution_x,sc.render.resolution_y=W,HH;sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Punchy';sc.view_settings.exposure=.3;sc.render.film_transparent=alpha
    w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;b=w.node_tree.nodes['Background'];b.inputs[0].default_value=(*srgb('2A1660'),1);b.inputs[1].default_value=.55
    def area(loc,e,col,sz,t=(0,0,.3)):
        l=bpy.data.lights.new('l','AREA');l.energy=e;l.color=srgb(col);l.size=sz;o=bpy.data.objects.new('l',l);bpy.context.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector(t)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
    area((-2.8,1.8,3.6),380,'FFD9A0',1.6);area((3.4,2.4,1.9),250,'8E5CFF',1.4);area((.5,-3.6,3.4),210,'FFE9CF',2.6);area((-3.6,-1.2,1.2),70,'36B4F0',1.5);area((0,4,1.6),160,'FF9A4D',1.2)
    if not alpha:
        pymesh([(-14,-9,0),(14,-9,0),(14,16,0),(-14,16,0)],[(0,1,2,3)],mat('table','1D0F45',.85,ior=1.12,c2='2A1660',ns=1.5,bump=.03,bs=3))
        q=random.Random(3)
        for i in range(46):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12,ring_count=8,radius=q.uniform(.035,.10),location=(q.uniform(-6.5,6.5),q.uniform(5,11),q.uniform(.05,3.6)));bpy.context.object.data.materials.append(mat('bk%d'%(i%4),['FFB347','F3A629','FF7A45','8E5CFF'][i%4],em=26))
    cd=bpy.data.cameras.new('c');cd.lens=66;cd.dof.use_dof=True;cd.dof.aperture_fstop=.75 if not alpha else 4;o=bpy.data.objects.new('c',cd);bpy.context.collection.objects.link(o)
    d=5.25*scale;el=math.radians(33);o.location=(.35*scale,-d*math.cos(el),d*math.sin(el)+.25);t=Vector((0,0,.30));o.rotation_euler=(t-o.location).to_track_quat('-Z','Y').to_euler();cd.dof.focus_distance=(o.location-Vector((0,-.35*scale,.45))).length;sc.camera=o
if __name__=='__main__':
    alpha='--alpha' in sys.argv;names=[a for a in sys.argv[1:] if a in D] or list(D);os.makedirs('food',exist_ok=True)
    for n in names:
        out=os.path.abspath(f"food/{n}{'_cut' if alpha else ''}.png")
        if os.path.exists(out) and '--force' not in sys.argv:continue
        reset();R.seed(sum(map(ord,n)));f,s=D[n];f();stage(s,alpha);bpy.context.scene.render.filepath=out;bpy.ops.render.render(write_still=True);print('DONE',n,flush=True)
