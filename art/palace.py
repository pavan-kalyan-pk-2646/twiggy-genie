"""Night palace backdrop (Cycles). A far courtyard seen between arches, plus a layered foreground is built live in Three.js."""
import bpy,math,random,os
from mathutils import Vector
from food import mat,pymesh,lathe,tube,reset,srgb,blob
reset();R=random.Random(11)
st=mat('stone','6A4BB5',.75,c2='3E2486',ns=.6,bump=.25,bs=2.5);st2=mat('stone2','4B2C96',.7,c2='2A1660',ns=.7,bump=.2,bs=3);gd=mat('gold','E9A23A',.3,1,bump=.1,bs=4);dome=mat('dome','8B6BE0',.45,coat=.3,c2='5427A8',ns=.5)
def onion(loc,r,h,m=dome):
    p=[(r*.86,0),(r*.98,h*.12),(r*1.06,h*.28),(r*1.0,h*.45),(r*.80,h*.62),(r*.50,h*.78),(r*.22,h*.90),(r*.06,h*1.0),(0,h*1.02)]
    q=[]
    for i in range(len(p)-1):
        for k in range(5):t=k/5;q.append((p[i][0]*(1-t)+p[i+1][0]*t,p[i][1]*(1-t)+p[i+1][1]*t))
    lathe(q+[p[-1]],m,64,loc);lathe([(r*.95,-.12*r),(r*1.02,-.05*r),(r*.95,.04*r)],gd,64,loc)
    lathe([(.0,h*1.0),(r*.05,h*1.02),(r*.12,h*1.08),(r*.04,h*1.14),(r*.08,h*1.19),(r*.02,h*1.25),(0,h*1.42)],gd,24,loc)
def cusp(w,h,n=9,dep=.18,N=90):
    """multifoil arch outline from left foot to right foot"""
    pts=[(-w,0)]
    for i in range(N+1):
        a=math.pi*(1-i/N);k=1-dep*abs(math.sin(a*n/1.0))**.0*0-dep*(1-abs(math.sin(a*n/2)))*.55;peak=1+.22*math.exp(-((a-math.pi/2)/.22)**2);pts.append((w*math.cos(a)*k,h+w*1.05*math.sin(a)*k*peak))
    return pts+[(w,0)]
def archwall(x0,y,w,h,ow,oh,m,depth=.6,trim=True):
    c=cusp(w,h);cu=bpy.data.curves.new('a','CURVE');cu.dimensions='2D';cu.fill_mode='BOTH';cu.extrude=depth/2;cu.bevel_depth=.03
    for loop in([(-ow,0),(ow,0),(ow,oh),(-ow,oh)],c[::-1]):
        s=cu.splines.new('POLY');s.points.add(len(loop)-1);s.use_cyclic_u=True
        for i,p in enumerate(loop):s.points[i].co=(*p,0,1)
    o=bpy.data.objects.new('a',cu);bpy.context.collection.objects.link(o);o.data.materials.append(m);o.location=(x0,y,0);o.rotation_euler=(math.pi/2,0,0)
    if trim:
        t=tube([(x0+x*.985,y-depth/2-.03,z) for x,z in c],.045,gd);t.data.splines[0].order_u=2
def chhatri(x,y,z,s):
    lathe([(0,0),(s*1.05,0),(s*1.05,s*.14),(0,s*.14)],st2,8,(x,y,z))
    for k in range(8):a=k*math.pi/4+.39;lathe([(s*.09,0),(s*.07,s*.1),(s*.06,s*1.0),(s*.1,s*1.1)],st,12,(x+s*.88*math.cos(a),y+s*.88*math.sin(a),z+s*.14))
    lathe([(s*.8,s*1.2),(s*1.25,s*1.16),(s*1.22,s*1.24),(s*.9,s*1.34),(0,s*1.34)],st2,8,(x,y,z));onion((x,y,z+s*1.36),s*.78,s*1.15)
# main facade
Y=16
for i in range(-4,5):
    w=1.05 if i else 1.75;x=i*3.0+(0 if i==0 else .75*(1 if i>0 else -1));archwall(x,Y,w,2.3 if i else 3.6,1.5 if i else 2.25,5.0 if i else 7.2,st)


pymesh([(-18,Y-.35,5.0),(18,Y-.35,5.0),(18,Y+.5,5.0),(-18,Y+.5,5.0),(-18,Y-.35,5.35),(18,Y-.35,5.35),(18,Y+.5,5.35),(-18,Y+.5,5.35)],[(0,1,5,4),(4,5,6,7),(0,3,2,1)],gd,False)
for i in range(-26,27):
    if abs(i)>4:lathe([(.0,0),(.16,0),(.2,.18),(.12,.36),(0,.46)],st2,10,(i*.55,Y,5.35))
onion((0,Y+2.5,8.2),2.9,4.4);lathe([(2.7,0),(2.7,1.2)],st,48,(0,Y+2.5,7.1))
for x in(-2.5,2.5):chhatri(x,Y+.4,7.2,.62)
for x in(-6.6,6.6):onion((x,Y+2,6.3),1.55,2.4);lathe([(1.45,0),(1.45,1.1)],st,40,(x,Y+2,5.3))
for x in(-11,11):
    lathe([(1.15,0),(1.0,3),(.95,8.2),(1.25,8.4),(1.25,8.6),(.95,8.7),(.9,10.6),(1.15,10.8),(1.15,10.95)],st,28,(x,Y-.6,0));chhatri(x,Y-.6,10.95,.95)
    for z in(3,5.6,8.5,10.85):lathe([(1.02,-.05),(1.12,0),(1.02,.05)],gd,28,(x,Y-.6,z))
for x in(-4.6,4.6):chhatri(x,Y+.2,5.35,.5)
def glow():
    m=bpy.data.materials.new('glow');m.use_nodes=True;N=m.node_tree.nodes;L=m.node_tree.links;b=next(x for x in N if x.type=='BSDF_PRINCIPLED');b.inputs['Base Color'].default_value=(.02,.01,.04,1)
    tc=N.new('ShaderNodeTexCoord');sp=N.new('ShaderNodeSeparateXYZ');c=N.new('ShaderNodeValToRGB');e=c.color_ramp.elements;e[0].position=.10;e[0].color=(*srgb('FFB04A'),1);e[1].position=.80;e[1].color=(*srgb('3A1470'),1);k=e.new(.38);k.color=(*srgb('D9542E'),1)
    w=N.new('ShaderNodeTexWave');w.inputs['Scale'].default_value=9;w.inputs['Distortion'].default_value=.6;mx=N.new('ShaderNodeMixRGB');mx.blend_type='MULTIPLY';mx.inputs[0].default_value=.55
    L.new(tc.outputs['Generated'],sp.inputs[0]);L.new(sp.outputs[2],c.inputs[0]);L.new(tc.outputs['Generated'],w.inputs[0]);L.new(c.outputs[0],mx.inputs[1]);L.new(w.outputs[0],mx.inputs[2]);L.new(mx.outputs[0],b.inputs['Emission Color']);b.inputs['Emission Strength'].default_value=1.0;return m
# a second row of columns inside, so the arches open onto a hall
for i in range(-12,13):lathe([(.16,0),(.13,.2),(.10,.4),(.09,2.6),(.16,2.9),(.2,3.0)],st2,12,(i*1.05+.5,Y+2.2,.3))
# water and steps
pymesh([(-40,-14,-.02),(40,-14,-.02),(40,Y-1.4,-.02),(-40,Y-1.4,-.02)],[(0,1,2,3)],mat('water','120A30',.06,coat=1,bump=.10,bs=2.2,c2='1C1048',ns=.4))
for k in range(3):pymesh([(-14+k,Y-1.6+k*.35,.12*k),(14-k,Y-1.6+k*.35,.12*k),(14-k,Y,.12*k+.0),(-14+k,Y,.12*k),(-14+k,Y-1.6+k*.35,.12*k-.2),(14-k,Y-1.6+k*.35,.12*k-.2)],[(0,1,2,3),(4,5,1,0)],st2,False)
pymesh([(-30,Y+3.6,-1),(30,Y+3.6,-1),(30,Y+3.6,7.4),(-30,Y+3.6,7.4)],[(0,1,2,3)],glow(),False)
fl=mat('flame','FFA63D',em=22)
for i in range(120):
    x=R.uniform(-13,13);z=R.choice([.42,.45,5.42]);blob((x,Y-1.0 if z<1 else Y-.2,z),(.035,.035,.06),fl,0,sub=2,rot=(0,0,0))
for i in range(70):blob((R.uniform(-12,12),R.uniform(1,Y-3),.06),(.03,.03,.045),fl,0,sub=2,rot=(0,0,0))
mo=mat('moon','FFE9C0',em=2.6);blob((-13,60,29),(2.7,.2,2.7),mo,0,rot=(0,0,0))
sc=bpy.context.scene;sc.render.engine='CYCLES';c=sc.cycles;c.samples=32;c.use_denoising=True;c.max_bounces=5;sc.render.resolution_x,sc.render.resolution_y=1920,1080;sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Punchy';sc.view_settings.exposure=.7
w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;N=w.node_tree.nodes;L=w.node_tree.links;bg=N['Background'];tc=N.new('ShaderNodeTexCoord');sp=N.new('ShaderNodeSeparateXYZ');cr=N.new('ShaderNodeValToRGB');e=cr.color_ramp.elements;e[0].position=0;e[0].color=(*srgb('E8703F'),1);e[1].position=.62;e[1].color=(*srgb('140A33'),1)
for p,cl in((.07,'B0459A'),(.18,'5427A8'),(.36,'24156A')):x=cr.color_ramp.elements.new(p);x.color=(*srgb(cl),1)
L.new(tc.outputs['Generated'],sp.inputs[0]);L.new(sp.outputs[2],cr.inputs[0]);n=N.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=3.2;n.inputs['Detail'].default_value=9;mp=N.new('ShaderNodeMapping');mp.inputs['Scale'].default_value=(1,1,3.6);L.new(tc.outputs['Generated'],mp.inputs[0]);L.new(mp.outputs[0],n.inputs['Vector'])
mx=N.new('ShaderNodeMixRGB');mx.blend_type='SCREEN';cr2=N.new('ShaderNodeValToRGB');cr2.color_ramp.elements[0].position=.52;cr2.color_ramp.elements[1].position=.85;cr2.color_ramp.elements[1].color=(*srgb('B06AE0'),1);L.new(n.outputs[0],cr2.inputs[0]);mx.inputs[0].default_value=.55;L.new(cr.outputs[0],mx.inputs[1]);L.new(cr2.outputs[0],mx.inputs[2]);L.new(mx.outputs[0],bg.inputs[0]);bg.inputs[1].default_value=.75
def area(loc,en,col,sz,t):
    l=bpy.data.lights.new('l','AREA');l.energy=en;l.color=srgb(col);l.size=sz;o=bpy.data.objects.new('l',l);bpy.context.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector(t)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
area((-16,-2,15),5200,'A9B8FF',7,(0,16,4));area((14,4,4),1500,'FF8A4A',5,(4,16,5));area((0,Y+3,2),900,'FFA040',6,(0,0,1));area((0,8,.6),700,'FFB45A',7,(0,16,5))
cd=bpy.data.cameras.new('c');cd.lens=27;o=bpy.data.objects.new('c',cd);bpy.context.collection.objects.link(o);o.location=(0,-6.5,2.6);o.rotation_euler=(Vector((0,16,5.4))-o.location).to_track_quat('-Z','Y').to_euler();sc.camera=o
sc.render.filepath=os.path.abspath('palace.png');bpy.ops.render.render(write_still=True);print('DONE palace')
