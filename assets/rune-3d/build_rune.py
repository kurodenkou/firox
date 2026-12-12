"""Build Rune in Blender 4.5. Run blender -b -t 8 --python build_rune.py."""
import math
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree
from math import sin, cos, pi

OUT = Path(__file__).resolve().parent
DETAIL_SCALE = math.sqrt(2)
SUPPORT_DROP = .052
GROUND_LEVEL = .045
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0

def material(name, color, glow=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = .65
    shader.inputs["Emission Color"].default_value = (*color, 1)
    shader.inputs["Emission Strength"].default_value = glow
    return mat

blue = material("Cobalt fur", (.022,.095,.34))
dark = material("Midnight blue", (.012,.031,.082))
light = material("Sky blue accents", (.042,.274,.64))
cream = material("Ivory", (.9,.78,.53))
gold = material("Amber iris", (.96,.42,.025), .17)
black = material("Pupil and mouth", (.004,.009,.023))
white = material("Eye glint", (1,.95,.83), .3)
orange = material("Outer flame", (.92,.064,.003), .27)
yellow = material("Inner flame", (1,.41,.016), .45)
membrane = material("Wing membrane", (.80,.146,.008), .12)
memb_light = material("Wing membrane gold", (.96,.292,.012), .12)

arm = bpy.data.armatures.new("Rune Skeleton")
rig = bpy.data.objects.new("Rune Rig", arm)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.show_in_front = True
bpy.ops.object.mode_set(mode="EDIT")

def bone(name, start, end, parent=None):
    b = arm.edit_bones.new(name)
    b.head, b.tail = start, end
    if parent:
        b.parent = arm.edit_bones[parent]

bone("Root",(0,0,0),(0,0,.35))
bone("Chest",(0,.30,.7),(0,-.18,1.50),"Root")
bone("Head",(0,-.40,1.62),(0,-.51,2.22),"Chest")
bone("Jaw",(0,-.693,1.818),(0,-1.245,1.802),"Head")
bone("Nose",(0,-1.155,1.941),(0,-1.408,1.902),"Head")
tail = [(0,.735,.51),(.27,1.00,.42),(.57,.88,.32),(.80,.64,.26),
        (.93,.35,.25),(.97,.04,.31),(1.06,-.16,.50)]
tail_bones = []
for i in range(len(tail)-1):
    name = f"Tail.{i+1:02}"
    bone(name,tail[i],tail[i+1],tail_bones[-1] if tail_bones else "Root")
    tail_bones.append(name)
bone("Flame",tail[-1],(1.23,-.10,.94),tail_bones[-1])
for side, s in (("L",1),("R",-1)):
    bone("Ear."+side,(s*.36,-.49,2.34),(s*.66,-.43,2.98),"Head")
    bone("Eye."+side,(s*.297,-.99,2.152),(s*.297,-.99,2.38),"Head")
    bone("Iris."+side,(s*.297,-.99,2.152),(s*.297,-.99,2.31),"Eye."+side)
    bone("Brow."+side,(s*.275,-.86,2.322),(s*.275,-.86,2.458),"Head")
    bone("Wing."+side,(s*.27,.05,1.34),(s*.83,.25,2.19),"Chest")
    bone("Wing tip."+side,(s*.83,.25,2.19),(s*1.91,.48,1.32),"Wing."+side)
    elbow = (s*.341,-.474,.650)
    hock = (s*.42,.31,.29)
    bone("Foreleg."+side,(s*.282,-.294,1.105),elbow,"Chest")
    paw_height=-SUPPORT_DROP
    wrist_point=(s*.328,-.58,.253+paw_height)
    bone("Forearm."+side,elbow,wrist_point,"Foreleg."+side)
    bone("Front paw."+side,wrist_point,(s*.328,-.80,.218+paw_height),"Forearm."+side)
    bone("Haunch."+side,(s*.34,.55,.58),hock,"Root")
    bone("Hock."+side,hock,(s*.423,.09,.14),"Haunch."+side)
bpy.ops.object.mode_set(mode="OBJECT")

def bind(obj, assignments):
    obj.parent = rig
    mod = obj.modifiers.new("Rune Skeleton","ARMATURE")
    mod.object = rig
    if isinstance(assignments,str):
        obj.vertex_groups.new(name=assignments).add(list(range(len(obj.data.vertices))),1,"REPLACE")
    else:
        for name, weights in assignments.items():
            group = obj.vertex_groups.new(name=name)
            for ids, weight in weights:
                group.add(list(ids),weight,"REPLACE")

def mesh(name, vertices, faces, mats, attach, material_ids=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices,[],faces)
    data.update()
    obj = bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    for mat in mats:
        data.materials.append(mat)
    for poly in data.polygons:
        poly.use_smooth = True
        if material_ids:
            poly.material_index = material_ids[poly.index]
    bind(obj,attach)
    return obj

def ell(name, at, scale, mat, attach, rot=(0,0,0), detail=(28,16)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=round(detail[0]*DETAIL_SCALE),ring_count=round(detail[1]*DETAIL_SCALE),location=at,rotation=rot)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    bind(obj,attach)
    return obj

def spline(values, steps):
    points = [Vector(v) for v in values]
    result = []
    for i in range(len(points)-1):
        a,b,c,d = (points[max(i-1,0)], points[i], points[i+1], points[min(i+2,len(points)-1)])
        for j in range(steps):
            t = j/steps
            result.append(.5*(2*b+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t**3))
    return result+[points[-1]]

def tube(name, knots, mat, attach, steps=5, rings=16, accent=None, flat=1, radial_profile=None):
    original_rings = rings
    steps, rings = round(steps*DETAIL_SCALE), round(rings*DETAIL_SCALE)
    path = spline(knots,steps)
    verts, faces, ids = [], [], []
    span = (path[-1].xyz-path[0].xyz).normalized()
    guide = Vector((0,0,1)) if name=="Tail" or abs(span.y)>.75 else Vector((0,1,0))
    for i, p in enumerate(path):
        tangent = (path[min(i+1,len(path)-1)].xyz-path[max(0,i-1)].xyz).normalized()
        u = (guide-guide.dot(tangent)*tangent).normalized()
        v = tangent.cross(u)
        for j in range(rings):
            a = 2*pi*j/rings
            radius = max(.004,p.w)
            if radial_profile is not None:
                radius *= radial_profile(i/(len(path)-1),a)
            verts.append(p.xyz+radius*(cos(a)*u+flat*sin(a)*v))
    for i in range(len(path)-1):
        for j in range(rings):
            k = (j+1)%rings
            faces.append((i*rings+j,i*rings+k,(i+1)*rings+k,(i+1)*rings+j))
            original_sector = int((j+.5)*original_rings/rings)
            dorsal = original_sector in (0,1,2,13,14,15)
            ids.append(int(bool(accent and dorsal)))
    faces.extend((tuple(reversed(range(rings))),tuple(range(len(verts)-rings,len(verts)))))
    ids.extend((0,0))
    if isinstance(attach,list):
        weights = {n:[] for n in attach}
        for i in range(len(path)):
            position = max(0,min(len(attach)-1,i/steps-.5))
            j = int(position)
            groups = [(j,1-(position-j))]
            if position>j:
                groups.append((j+1,position-j))
            for index, weight in groups:
                weights[attach[index]].append((range(i*rings,(i+1)*rings),weight))
        attach = weights
    if callable(attach):
        attach=attach(verts)
    return mesh(name,verts,faces,[mat,accent] if accent else [mat],attach,ids)

EAR_RINGS = 16
EAR_EDGE_POINTS = 70

def sculpt_ear(side, sign):
    """Build a single thick pinna with a recessed front and rounded rear."""
    perimeter = [
        (.267,-.449,2.231),(.472,-.412,2.260),(.564,-.351,2.441),
        (.631,-.306,2.664),(.676,-.275,2.887),(.692,-.266,3.012),
        (.628,-.305,2.970),(.522,-.391,2.877),(.405,-.488,2.718),
        (.313,-.537,2.501),
    ]
    perimeter = [(sign*x,y,z) for x,y,z in perimeter]
    edge = spline([perimeter[-1],*perimeter,perimeter[0],perimeter[1]],7)[7:7*(len(perimeter)+1)]
    center = Vector((sign*.485,-.419,2.612))
    verts = list(edge)
    faces = []
    n = len(edge)
    for front in (True,False):
        previous = 0
        for ring in range(1,EAR_RINGS):
            radius = 1-ring/EAR_RINGS
            start = len(verts)
            for p in edge:
                point = center.lerp(p,radius)
                if front:
                    # Lift the rolling lip and recess the lamina into the rim.
                    point.y += .071*(1-radius**2)-.052*sin(pi*radius)**3
                else:
                    point.y += .148*math.sqrt(1-radius**2)
                verts.append(point)
            for j in range(n):
                k = (j+1)%n
                face = (previous+j,previous+k,start+k,start+j)
                faces.append(face if front else tuple(reversed(face)))
            previous = start
        middle = center.copy()
        middle.y += .071 if front else .148
        verts.append(middle)
        for j in range(n):
            face = (previous+j,previous+(j+1)%n,len(verts)-1)
            faces.append(face if front else tuple(reversed(face)))
    if sign<0:
        faces=[tuple(reversed(f)) for f in faces]
    return mesh("Rune ear."+side,verts,faces,[blue],"Ear."+side)

def smoothstep(a,b,value):
    t=max(0,min(1,(value-a)/(b-a)))
    return t*t*(3-2*t)

def skull_section(z):
    mid_y=-.51+.030*smoothstep(2.10,2.51,z)
    width=.583*(.90+.10*smoothstep(1.78,2.143,z)-.087*smoothstep(2.26,2.53,z))
    depth=.531*(1-.085*smoothstep(2.19,2.50,z))
    return mid_y,width,depth

HORN_STEPS = 12
HORN_RINGS = 34

def horn_phase(t,angle):
    return 2*pi*(5.45*t+.13*sin(angle)+.045*sin(2*angle))

def horn_radius(t,angle):
    return 1+.045*cos(angle*7)*sin(pi*t)+.075*cos(horn_phase(t,angle))**6*(1-t)

# Seated anatomy, with a large fox-like head and lighter bib and muzzle.
# A continuous torso narrows at the waist before opening into the ribcage.
body_sections = spline([
    (.20,.39,.095,.216),(.32,.39,.328,.442),(.53,.37,.399,.528),
    (.72,.29,.350,.470),(.93,.15,.300,.399),(1.17,-.035,.330,.406),
    (1.37,-.168,.357,.379),(1.57,-.311,.281,.315),(1.77,-.425,.178,.225),
    (1.88,-.461,.097,.133),
],6)
body_verts, body_faces = [], []
body_weights = {"Root":[],"Chest":[]}
body_rings = 64
for i,(z,y,width,depth) in enumerate(body_sections):
    for j in range(body_rings):
        angle=2*pi*j/body_rings
        body_verts.append((width*cos(angle),y+depth*sin(angle),z))
    first=i*body_rings
    blend=max(0,min(1,(z-.68)/.64))
    blend=blend*blend*(3-2*blend)
    ids=range(first,first+body_rings)
    if blend<1:
        body_weights["Root"].append((ids,1-blend))
    if blend>0:
        body_weights["Chest"].append((ids,blend))
    if i==0:
        continue
    for j in range(body_rings):
        k=(j+1)%body_rings
        body_faces.append((first-body_rings+j,first-body_rings+k,first+k,first+j))
body_faces.append(tuple(reversed(range(body_rings))))
body_faces.append(tuple(range(len(body_verts)-body_rings,len(body_verts))))
mesh("Waisted torso",body_verts,body_faces,[blue],body_weights)
for side in (-1,1):
    for i,(x,y,z,tip_x,tip_z) in enumerate((
        (.15,-.337,1.48,.31,1.31),(.18,-.324,1.33,.307,1.13),
        (.124,-.335,1.18,.215,.993),
    )):
        tube(f"Chest ruff {side}.{i}",[(side*x,y,z,.105),
             (side*tip_x*.81,y+.012,(z+tip_z)*.5,.071),
             (side*tip_x,y+.03,tip_z,.005)],blue,"Chest",flat=.75)

skull=ell("Head",(0,-.51,2.026),(.583,.531,.508),blue,"Head",detail=(48,32))
for vert in skull.data.vertices:
    y,width,depth=skull_section(vert.co.z+2.026)
    vert.co.x *= width/.583
    vert.co.y = vert.co.y*depth/.531 + y+.51
skull.data.update()
# Cross-sections of the tapered snout, from the cheek line to the nose.
muzzle_sections = [
    (-.73,1.966,.407,.240),(-.87,1.949,.350,.204),
    (-1.035,1.919,.272,.165),(-1.185,1.894,.185,.122),
    (-1.318,1.886,.119,.091),(-1.397,1.891,.066,.054),
]
muzzle_verts, muzzle_faces, muzzle_mats = [], [], []
radial = 56
sections = spline(muzzle_sections,7)
for y,z,width,height in sections:
    for j in range(radial):
        angle=2*pi*j/radial
        muzzle_verts.append((width*cos(angle),y,z+height*sin(angle)))
for i in range(len(sections)-1):
    for j in range(radial):
        k=(j+1)%radial
        muzzle_faces.append((i*radial+j,i*radial+k,(i+1)*radial+k,(i+1)*radial+j))
        muzzle_mats.append(int((j+.5)/radial<.10 or (j+.5)/radial>=.40))
muzzle_faces.append(tuple(range(len(muzzle_verts)-radial,len(muzzle_verts))))
muzzle_faces.append(tuple(reversed(range(radial))))
muzzle_mats.extend((1,0))
mesh("Fox muzzle",muzzle_verts,muzzle_faces,[blue,cream],"Head",muzzle_mats)
ell("Lower jaw",(0,-.990,1.811),(.232,.277,.093),cream,"Head")
for side,s in (("L",1),("R",-1)):
    def xyz(points):
        return [(s*x,y,z) for x,y,z in points]
    def knots(points):
        return [(s*x,y,z,r) for x,y,z,r in points]

    for i,(z,root_width,tip_x,tip_z) in enumerate(
        ((1.940,.122,.676,1.930),(2.024,.142,.735,1.997),(1.880,.096,.596,1.861))
    ):
        tube(f"Cheek tuft {i}.{side}",knots([(.333,-.675,z,root_width),
             (.508,-.588,z+.012,root_width*.74),(tip_x,-.535,tip_z,.005)]),
             blue,"Head",flat=.68)
    # Project the eyes and brow onto the head so their silhouette follows the fur.
    e = "Eye."+side
    def face_depth(x,z):
        y,width,depth=skull_section(z)
        radius = (x/width)**2 + ((z-2.026)/.508)**2
        return y-depth*math.sqrt(max(0,1-radius))

    def corneal_curve(x,z):
        u=(x-.290)/.139
        v=(z-2.147-.031*u)/.077
        return .023*max(0,1-u*u-v*v)**1.35

    def facial_patch(name, cx, cz, width, height, lift, rise, shape, mat, joint, curved=False):
        def point(u,v):
            x,z = cx+width*u, cz+height*v+rise*u
            bulge=corneal_curve(x,z) if curved else 0
            return (s*x,face_depth(x,z)-lift-bulge,z)
        verts=[point(0,0)]
        faces=[]
        sectors=56
        for row in range(1,7):
            scale=row/6
            for j in range(sectors):
                theta=2*pi*j/sectors
                u=cos(theta)
                v=math.copysign(abs(sin(theta))**shape,sin(theta))
                verts.append(point(scale*u,scale*v))
        for j in range(sectors):
            k=(j+1)%sectors
            faces.append((0,1+j,1+k))
            for row in range(5):
                index=1+row*sectors
                faces.append((index+j,index+sectors+j,index+sectors+k,index+k))
        if s<0:
            faces=[tuple(reversed(face)) for face in faces]
        mesh(name+"."+side,verts,faces,[mat],joint)

    facial_patch("Almond eyelid",.297,2.152,.180,.103,.037,.047,1.85,dark,e)
    facial_patch("Amber eye",.290,2.147,.139,.077,.042,.031,1.67,gold,"Iris."+side,curved=True)
    facial_patch("Slit pupil",.285,2.152,.023,.068,.046,0,1.22,black,"Iris."+side,curved=True)
    facial_patch("Eye glint",.266,2.183,.012,.015,.049,.002,1.0,white,"Iris."+side,curved=True)
    facial_patch("Eye glint mote",.277,2.163,.005,.006,.048,0,1.0,white,"Iris."+side,curved=True)
    facial_patch("Blue brow",.274,2.321,.120,.021,.013,.035,1.6,light,"Brow."+side)
    sculpt_ear(side,s)
    tube("Swept horn."+side,knots([(.19,-.549,2.43,.123),(.213,-.483,2.59,.111),
          (.256,-.354,2.76,.092),(.309,-.193,2.91,.069),(.353,.03,3.065,.042),
          (.391,.25,3.213,.004)]),light,"Head",steps=HORN_STEPS,rings=HORN_RINGS,radial_profile=horn_radius)

    leg = "Foreleg."+side
    forearm = "Forearm."+side
    elbow_profile = (.341,-.474,.650,.111)
    paw_height=-SUPPORT_DROP
    ell("Front shoulder."+side,(s*.269,-.257,1.065),(.151,.193,.218),
        blue,leg,(.14,0,-s*.12),detail=(42,28))
    tube("Foreleg."+side,knots([(.273,-.280,1.128,.128),elbow_profile,
         (.328,-.58,.229+paw_height,.088)]),blue,[leg,forearm],steps=24,rings=40)
    paw = "Front paw."+side
    ell("Front paw."+side,(s*.333,-.615,.197+paw_height),(.156,.218,.103),dark,paw,detail=(48,30))
    h = "Haunch."+side
    hock = "Hock."+side
    ell("Round haunch."+side,(s*.345,.50,.56),(.255,.367,.399),blue,h,(-.28,0,0),detail=(56,36))
    tube("Hind leg."+side,knots([(.354,.54,.50,.170),(.403,.31,.29,.139),
        (.423,.115,.152,.128)]),blue,[h,hock],steps=20,rings=40)
    ell("Hind paw."+side,(s*.423,.142,.141),(.190,.282,.097),dark,hock,detail=(48,30))
    for label,x,y,z,spacing,joint in (
        ("Front",s*.333,-.792,.185+paw_height,.085,paw),
        ("Hind",s*.423,-.088,.135,.102,hock),
    ):
        for j in (-1,0,1):
            toe_x=x+j*spacing
            toe_y=y+.018*abs(j)
            # Leave a rounded toe tip with a small chipped-keratin silhouette beyond it.
            ell(f"{label} toe {j}.{side}",(toe_x,toe_y,z),
                (.061,.108,.044),dark,joint,detail=(32,20))
            tube(f"{label} claw {j}.{side}",[
                (toe_x,toe_y-.055,z+.014,.026),
                (toe_x,toe_y-.098,z+.013,.024),
                (toe_x,toe_y-.126,z-.001,.014),
                (toe_x,toe_y-.148,z-.026,.003),
            ],dark,joint,steps=6,rings=20,flat=.84)

    # Four curved fingers share their boundary curves with the orange webbing.
    wing = "Wing."+side
    wing_tip = "Wing tip."+side
    root=(.207,.038,1.322)
    wrist=(.83,.25,2.19)
    corners=[(1.94,.50,1.28),(1.56,.50,1.36),(1.18,.46,1.33),
             (.765,.30,1.36),root]
    ribs=[
        [wrist,(1.17,.279,2.165),(1.61,.385,1.88),corners[0]],
        [wrist,(1.08,.301,1.966),(1.35,.416,1.625),corners[1]],
        [wrist,(.933,.282,1.94),(1.065,.366,1.59),corners[2]],
        [wrist,(.822,.254,1.909),(.825,.276,1.581),corners[3]],
        [wrist,(.694,.19,1.985),(.54,.141,1.63),root],
    ]
    scallops=[
        [corners[0],(1.817,.49,1.529),(1.680,.48,1.554),corners[1]],
        [corners[1],(1.429,.47,1.565),(1.292,.44,1.568),corners[2]],
        [corners[2],(1.046,.411,1.536),(.901,.35,1.552),corners[3]],
        [corners[3],(.625,.244,1.489),(.455,.15,1.412),root],
    ]

    def flex(vertices):
        weights={wing:[],wing_tip:[]}
        for i,vertex in enumerate(vertices):
            blend=max(0,min(1,(abs(vertex[0])-.65)/.45))
            if blend<1:
                weights[wing].append(([i],1-blend))
            if blend>0:
                weights[wing_tip].append(([i],blend))
        return weights

    rib_samples=[spline(xyz(segment),7) for segment in ribs]
    for i,segment in enumerate(scallops):
        edge=spline(xyz(segment),12)
        left,right=rib_samples[i:i+2]
        verts=[Vector((s*wrist[0],wrist[1],wrist[2]))]
        faces=[]
        n=len(edge)
        web_coordinates=[(.5,0)]
        for row in range(1,len(left)):
            t=row/(len(left)-1)
            for j,end in enumerate(edge):
                v=j/(n-1)
                arc=end-left[-1].lerp(right[-1],v)
                pt=left[row].lerp(right[row],v)+t*arc
                pt.y-=.027*sin(pi*t)*sin(pi*v)
                verts.append(pt)
                web_coordinates.append((v,t))
        faces.extend((0,j+1,j+2) for j in range(n-1))
        for row in range(len(left)-2):
            for j in range(n-1):
                k=1+row*n+j
                faces.append((k,k+n,k+n+1,k+1))
        if s>0:
            faces=[tuple(reversed(face)) for face in faces]
        obj=mesh(f"Wing web {i}.{side}",verts,faces,[memb_light if i%2 else membrane],flex(verts))
        web_uv=obj.data.uv_layers.new(name="Membrane layout")
        for loop in obj.data.loops:
            web_uv.data[loop.index].uv=web_coordinates[loop.vertex_index]
        solid=obj.modifiers.new("Membrane thickness","SOLIDIFY")
        solid.thickness=.012
        solid.offset=0
        bpy.context.view_layer.objects.active=obj
        bpy.ops.object.modifier_move_up(modifier=solid.name)
        bpy.ops.object.modifier_apply(modifier=solid.name)

    for i,segment in enumerate(ribs):
        leading=i in (0,4)
        radii=(.071,.057,.040,.011) if leading else (.035,.037,.030,.015)
        if i==4:
            radii=(.071,.057,.062,.071)
        spine = [(*p,r) for p,r in zip(xyz(segment),radii)]
        tube(f"Wing spar {i}.{side}",spine,
             blue if leading else dark,flex,rings=20)
    tube("Wing shoulder."+side,knots([(.165,-.072,1.31,.121),(.320,.035,1.431,.117),
         (.546,.142,1.675,.044)]),blue,["Chest",wing],
         steps=12,rings=30,flat=.76)
    for i,segment in enumerate(scallops):
        tube(f"Wing hem {i}.{side}",[(*p,.013) for p in xyz(segment)],dark,flex,rings=10)
    tube("Wing hook."+side,knots([(.818,.25,2.126,.073),(.818,.246,2.27,.058),
         (.875,.248,2.411,.006)]),light,wing_tip,rings=14)

ell("Nose",(0,-1.388,1.909),(.093,.072,.054),dark,"Nose",(-.20,0,0))

# The tail flares at the haunch and pinches into a lifted, fire-tipped brush.
tube("Tail",[(*p,r) for p,r in zip(tail,(.157,.199,.201,.178,.141,.105,.047))],
     blue,tail_bones,steps=9,rings=28,accent=light,flat=1.08)
origin=Vector(tail[-1])
flames=[
    ("Outer flame",orange,[((.031,.012,-.032),.102),((-.067,0,.058),.160),
        ((-.184,.011,.205),.168),((-.213,.032,.397),.143),
        ((-.184,.065,.564),.114),((-.247,.088,.742),.062),
        ((-.389,.118,.887),.005)]),
    ("Gold flame",yellow,[((.014,-.025,-.012),.067),((-.083,-.091,.112),.096),
        ((-.180,-.096,.255),.113),((-.225,-.074,.407),.081),
        ((-.214,-.047,.554),.044),((-.283,-.041,.683),.005)]),
    ("Outer lick",orange,[((-.082,.015,.064),.104),((-.253,.015,.125),.106),
        ((-.366,.023,.259),.087),((-.431,.051,.413),.057),
        ((-.387,.064,.533),.005)]),
    ("Gold lick",yellow,[((-.017,.017,.049),.071),((.018,.026,.193),.083),
        ((.043,.047,.333),.060),((.004,.069,.453),.038),
        ((.043,.081,.572),.005)]),
    ("Blue flame wisp",light,[((-.426,.052,.452),.031),((-.475,.066,.541),.046),
        ((-.489,.078,.644),.034),((-.560,.096,.743),.004)]),
]
for name,mat,profile in flames:
    points = [(*(origin+Vector((-x,y,z))*.67),radius*.67) for (x,y,z),radius in profile]
    tube(name,points,mat,"Flame",steps=9,rings=24,flat=.62)
ell("Floating ember",origin+Vector((.422,.100,1.012))*.67,(.018,.016,.036),
    yellow,"Flame",(0,.40,0))

def merge_skin(name, verts, faces, resolution, iterations):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts,[],faces)
    data.update()
    obj = bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    data.remesh_voxel_size = resolution
    data.use_remesh_preserve_volume = True
    bpy.ops.object.voxel_remesh()
    smooth = obj.modifiers.new("Blend skin junctions","SMOOTH")
    smooth.factor = .9
    smooth.iterations = iterations
    bpy.ops.object.modifier_apply(modifier=smooth.name)

    data = obj.data
    surface = bmesh.new()
    surface.from_mesh(data)
    unseen = set(surface.verts)
    islands = []
    while unseen:
        pending = [unseen.pop()]
        island = []
        while pending:
            vertex = pending.pop()
            island.append(vertex)
            for edge in vertex.link_edges:
                neighbor = edge.other_vert(vertex)
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    pending.append(neighbor)
        islands.append(island)
    fragments = [vertex for island in sorted(islands,key=len)[:-1] for vertex in island]
    bmesh.ops.delete(surface,geom=fragments,context="VERTS")
    surface.to_mesh(data)
    surface.free()
    for poly in data.polygons:
        poly.use_smooth = True
    return obj

def painted_surface(data, mat):
    nodes = mat.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    fur = nodes.new("ShaderNodeVertexColor")
    fur.layer_name = "Surface Color"
    mat.node_tree.links.new(fur.outputs["Color"],shader.inputs["Base Color"])
    data.materials.clear()
    data.materials.append(mat)
    colors = data.color_attributes.new(name="Surface Color",type="FLOAT_COLOR",domain="POINT")
    data.color_attributes.active_color = colors
    return colors

def coat_surface(data, name, face=False):
    mat=material(name,(1,1,1))
    colors=painted_surface(data,mat)
    nodes=mat.node_tree.nodes
    links=mat.node_tree.links
    shader=nodes.get("Principled BSDF")
    shader.inputs["Sheen Weight"].default_value=.26 if face else .34
    shader.inputs["Sheen Roughness"].default_value=.53
    shader.inputs["Sheen Tint"].default_value=(.25,.40,.61,1)
    shader.inputs["Roughness"].default_value=.76
    # Submillimeter striations for close studio renders. Color variation is baked into the GLB.
    coords=nodes.new("ShaderNodeTexCoord")
    stretch=nodes.new("ShaderNodeVectorMath")
    stretch.operation="MULTIPLY"
    stretch.inputs[1].default_value=(8,2.7,10) if face else (8,8,2.4)
    fur=nodes.new("ShaderNodeTexNoise")
    fur.inputs["Scale"].default_value=19
    fur.inputs["Detail"].default_value=2.2
    bump=nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value=.26
    bump.inputs["Distance"].default_value=.012
    links.new(coords.outputs["Generated"],stretch.inputs[0])
    links.new(stretch.outputs["Vector"],fur.inputs["Vector"])
    links.new(fur.outputs["Fac"],bump.inputs["Height"])
    links.new(bump.outputs["Normal"],shader.inputs["Normal"])
    return colors

def painted_stroke(coordinates, controls):
    """A variable-width painted stroke evaluated in the surface's resting pose."""
    stroke=np.zeros(len(coordinates),dtype="f4")
    points=spline(controls,5)
    for a,b in zip(points,points[1:]):
        start=np.array(a[:2])
        axis=np.array(b[:2])-start
        relative=coordinates-start
        t=np.clip(np.sum(relative*axis,axis=1)/np.dot(axis,axis),0,1)
        distance=np.linalg.norm(relative-t[:,None]*axis,axis=1)
        width=np.maximum(.004,a.z+(b.z-a.z)*t)
        edge=np.clip((width-distance)/.018,0,1)
        stroke=np.maximum(stroke,edge*edge*(3-2*edge))
    return stroke

def continuous_body():
    """Fuse the skin surfaces, then recover and diffuse their deformation weights."""
    parts = [
        obj for obj in bpy.context.scene.objects
        if obj.name.startswith(("Waisted torso","Foreleg.","Front shoulder.","Front paw.","Hind leg.",
                                "Hind paw.","Round haunch.","Front toe ","Hind toe ","Chest ruff ","Wing shoulder."))
        or obj.name=="Tail"
    ]
    names = sorted({g.name for obj in parts for g in obj.vertex_groups})
    columns = {name:i for i,name in enumerate(names)}
    verts, faces, triangles, source_weights, source_tail = [], [], [], [], []
    for obj in parts:
        offset = len(verts)
        obj.data.calc_loop_triangles()
        verts.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend(tuple(offset+i for i in f.vertices) for f in obj.data.polygons)
        triangles.extend(tuple(offset+i for i in f.vertices) for f in obj.data.loop_triangles)
        source_tail.extend((obj.name=="Tail",obj.name=="Tail" and obj.data.polygons[tri.polygon_index].material_index==1)
                           for tri in obj.data.loop_triangles)
        for v in obj.data.vertices:
            w = np.zeros(len(names),dtype=np.float32)
            for g in v.groups:
                w[columns[obj.vertex_groups[g.group].name]] = g.weight
            source_weights.append(w)

    lookup = BVHTree.FromPolygons(verts,triangles,all_triangles=True)
    source_weights = np.asarray(source_weights)
    obj = merge_skin("Rune body",verts,faces,.015,13)
    data = obj.data
    w = np.zeros((len(data.vertices),len(names)),dtype=np.float32)
    tail_regions = np.zeros((len(data.vertices),2),dtype=np.float32)
    for v in data.vertices:
        p,_,face,_ = lookup.find_nearest(v.co)
        tail_regions[v.index] = source_tail[face]
        a,b,c = triangles[face]
        edge1,edge2 = verts[b]-verts[a],verts[c]-verts[a]
        delta = p-verts[a]
        d11,d12,d22 = edge1.dot(edge1),edge1.dot(edge2),edge2.dot(edge2)
        denom = d11*d22-d12*d12
        if denom > 1e-16:
            t = (d22*delta.dot(edge1)-d12*delta.dot(edge2))/denom
            u = (d11*delta.dot(edge2)-d12*delta.dot(edge1))/denom
            w[v.index] = (1-t-u)*source_weights[a]+t*source_weights[b]+u*source_weights[c]
        else:
            w[v.index] = source_weights[a]

    edges = np.array([tuple(e.vertices) for e in data.edges],dtype=np.int32)
    start,end = np.concatenate([edges,edges[:,::-1]],axis=0).T
    valence = np.maximum(1,np.bincount(start,minlength=len(w)))[:,None]
    for _ in range(7):
        neighbor = np.zeros_like(w)
        np.add.at(neighbor,start,w[end])
        w = .46*w+.54*(neighbor/valence)
    for _ in range(5):
        neighbor = np.zeros_like(tail_regions)
        np.add.at(neighbor,start,tail_regions[end])
        tail_regions=.37*tail_regions+.63*neighbor/valence
    ordering = np.argsort(w,axis=1)[:,:-4]
    np.put_along_axis(w,ordering,0,axis=1)
    w = np.maximum(w,0)
    w /= w.sum(axis=1,keepdims=True)
    assignments = {
        name:[([index],float(weight)) for index,weight in enumerate(w[:,column]) if weight>0]
        for column,name in enumerate(names)
    }
    bind(obj,assignments)

    # The bib and dark paws live on a continuous surface instead of separate shells.
    colors = coat_surface(data,"Cobalt coat")
    base = Vector(blue.diffuse_color[:3])
    ivory = Vector(cream.diffuse_color[:3])
    paws = Vector(dark.diffuse_color[:3])
    highlight = Vector(light.diffuse_color[:3])
    locations = np.asarray([tuple(v.co) for v in data.vertices],dtype="f4")
    leg_sweep = painted_stroke(locations[:,1:3],[
        (-.202,1.293,.008),(-.311,1.129,.045),(-.394,.908,.044),
        (-.489,.703,.029),(-.569,.537,.006),
    ])
    haunch_arc = painted_stroke(locations[:,1:3],[
        (.221,.415,.008),(.211,.554,.034),(.294,.697,.059),
        (.443,.773,.068),(.621,.771,.045),(.754,.692,.007),
    ])
    leg_area=w[:,columns["Foreleg.L"]]+w[:,columns["Foreleg.R"]]
    haunch_area=w[:,columns["Haunch.L"]]+w[:,columns["Haunch.R"]]
    for vertex in data.vertices:
        x,y,z = vertex.co
        grain = noise.noise_vector(Vector((x*58+(z-.8)**2*13,y*51,z*19)))[0]
        mottling = noise.noise_vector(vertex.co*6)[0]
        wash = smoothstep(.24,.49,abs(x))*smoothstep(.65,1.49,z)*.16
        color = base.lerp(highlight,wash)*(1+.095*grain+.14*mottling)
        ridge = (1-smoothstep(.025,.31,abs(x)+.018*grain))*smoothstep(.0,.49,y)
        ridge *= smoothstep(.57,1.10,z)
        color = color.lerp(paws,.40*ridge)
        front = smoothstep(.33,.48,-y)
        bib_width = .268-.125*(max(0,1.43-z)/.64)**.7
        bib_tip = .795 + .22*min(1,abs(x)/.27) + .043*sin(x*48+1)
        bib = front*smoothstep(-.021,.016,bib_width-abs(x)+.008*grain)
        bib *= smoothstep(-.026,.020,z-bib_tip+.013*grain)
        color = color.lerp(ivory*(.96+.07*grain+.05*mottling),bib)
        sock_height = .265
        sock = (1-smoothstep(-.047,.058,z-sock_height+.011*grain))
        sock *= smoothstep(.14,.30,abs(x))
        color = color.lerp(paws*(1+.16*grain),sock)
        side=smoothstep(.23,.49,abs(x))
        sweep=max(leg_sweep[vertex.index]*leg_area[vertex.index]*.47,
                  haunch_arc[vertex.index]*haunch_area[vertex.index]*.88)*side
        color=color.lerp(highlight*(1+.08*grain),sweep)
        belly=(1-smoothstep(.38,.73,z))*smoothstep(-.38,-.13,y)
        belly*=1-smoothstep(.13,.34,abs(x))
        color=color.lerp(paws,.57*belly)
        tail_mask,stripe=tail_regions[vertex.index]
        mask=tail_mask*smoothstep(.67,.97,math.hypot(x,y))
        tip_wash=base.lerp(paws,.31+.20*(1-smoothstep(.20,.45,z)))
        tip_wash=tip_wash.lerp(highlight,smoothstep(.20,.82,stripe)*.92)
        color=color.lerp(tip_wash*(1+.1*grain),mask*.92)
        colors.data[vertex.index].color = (*color,1)
    for poly in data.polygons:
        poly.use_smooth = True
    for part in parts:
        bpy.data.objects.remove(part,do_unlink=True)


def muzzle_skin(vertices):
    weights={"Head":[],"Jaw":[],"Nose":[]}
    for i,(_,y,z) in enumerate(vertices):
        jaw=.91*smoothstep(.789,1.255,-y)*(1-smoothstep(1.803,1.91,z))
        nose=.95*smoothstep(1.118,1.395,-y)*smoothstep(1.884,1.944,z)
        for name,weight in (("Head",1-jaw-nose),("Jaw",jaw),("Nose",nose)):
            if weight>0:
                weights[name].append(([i],weight))
    return weights

def continuous_head():
    parts = [obj for obj in bpy.context.scene.objects
             if obj.name in ("Head","Fox muzzle","Lower jaw") or obj.name.startswith("Cheek tuft ")]
    verts,faces = [],[]
    for part in parts:
        offset=len(verts)
        verts.extend(part.matrix_world @ vertex.co for vertex in part.data.vertices)
        faces.extend(tuple(offset+index for index in poly.vertices) for poly in part.data.polygons)
    head = merge_skin("Rune head",verts,faces,.008,14)
    bind(head,muzzle_skin([v.co for v in head.data.vertices]))
    colors=coat_surface(head.data,"Facial coat",face=True)
    cobalt=Vector(blue.diffuse_color[:3])
    amber=Vector(cream.diffuse_color[:3])
    sky=Vector(light.diffuse_color[:3])
    for vertex in head.data.vertices:
        x,y,z=vertex.co
        grain=noise.noise_vector(Vector((x*30,y*64,(z+abs(x)*.31)*83)))[0]
        low=noise.noise_vector(vertex.co*8)[0]
        mask_edge=1.934 + .060*smoothstep(.91,1.23,-y) + .047*smoothstep(.27,.61,abs(x))
        mask_edge-=.060*smoothstep(.08,.25,abs(x))*(1-smoothstep(.27,.52,abs(x)))
        cheek=smoothstep(.38,.57,abs(x))*smoothstep(.40,.58,-y)
        forward=max(smoothstep(.53,.76,-y),cheek)
        tan=forward*(1-smoothstep(-.014,.014,z-mask_edge+.009*grain))
        temple=smoothstep(.23,.58,abs(x))*smoothstep(1.97,2.4,z)
        color=cobalt.lerp(sky,temple*.10)*(1+.08*grain+.13*low)
        color=color.lerp(amber*(.94+.074*grain+.065*low),tan)
        spotted=0
        for center_x,center_z,diameter in (
            (.097,1.911,.010),(.151,1.905,.012),(.183,1.879,.010),
            (.113,1.879,.008),(.151,1.866,.008),
        ):
            distance=math.hypot(abs(x)-center_x,z-center_z)
            spotted=max(spotted,1-smoothstep(.2*diameter,diameter,distance))
        color=color.lerp(cobalt,.46*spotted*smoothstep(.96,1.15,-y)*tan)
        colors.data[vertex.index].color=(*color,1)
    for part in parts:
        bpy.data.objects.remove(part,do_unlink=True)

    surface=BVHTree.FromPolygons([v.co for v in head.data.vertices],
                                 [tuple(p.vertices) for p in head.data.polygons])
    for side,sign in (("L",1),("R",-1)):
        authored=[(.038,-1.396,1.862),(.104,-1.319,1.846),(.163,-1.198,1.831),
                  (.250,-1.050,1.850),(.335,-.912,1.904),(.349,-.897,1.928)]
        curve=spline([(sign*x,y,z) for x,y,z in authored],4)
        line=[]
        for i,point in enumerate(curve):
            closest,normal,_,_=surface.find_nearest(point)
            fraction=i/(len(curve)-1)
            radius=.0038+.0062*sin(pi*fraction)**.68
            line.append((*(closest+normal*.003),radius))
        tube("Smile."+side,line,black,muzzle_skin,steps=2,rings=10)

def groom_surface(obj, label, guides, depth, mat):
    """Place tapered, closed locks along a combed direction on the front of a sculpt."""
    data=obj.data
    paint=data.color_attributes["Surface Color"].data
    bvh=BVHTree.FromPolygons([v.co for v in data.vertices],
                            [tuple(p.vertices) for p in data.polygons])
    verts,faces,colors=[],[],[]
    assignment={group.name:[] for group in obj.vertex_groups}
    steps,sides=10,8
    for start,finish,width,arch in guides:
        wx,wz=start
        root,root_normal,root_face,_=bvh.ray_cast(Vector((wx,-3,wz)),Vector((0,1,0)))
        if root is None:
            continue
        birth=data.polygons[root_face].vertices
        tint=Vector((0,0,0))
        weights={}
        for index in birth:
            tint+=Vector(paint[index].color[:3])/len(birth)
            for g in data.vertices[index].groups:
                weights[g.group]=weights.get(g.group,0)+g.weight/len(birth)
        influences=sorted(weights.items(),key=lambda entry:entry[1],reverse=True)[:4]
        summed=sum(amount for _,amount in influences)
        offset=len(verts)
        last_normal=root_normal
        previous=root
        for row in range(steps+1):
            t=row/steps
            x=wx+(finish[0]-wx)*t
            z=wz+(finish[1]-wz)*t
            hit,normal,_,_=bvh.ray_cast(Vector((x,-3,z)),Vector((0,1,0)))
            if hit is None:
                hit=Vector((x,previous.y+.014,z))
                normal=last_normal
            previous,last_normal=hit,normal
            outward=normal.lerp(Vector((0,-1,0)),.58).normalized()
            forward=Vector((finish[0]-wx,0,finish[1]-wz)).normalized()
            across=forward.cross(outward).normalized()
            up=across.cross(forward).normalized()
            center=hit+outward*(depth*sin(pi*t)**.9+arch*t*t-.011*(1-t))
            sweep=.34+.66*sin(pi*t)**.7
            radius=max(.001,width*sweep*(1-t)**.62)
            for section in range(sides):
                theta=2*pi*section/sides
                verts.append(center+radius*(cos(theta)*across+.42*sin(theta)*up))
                color=tint*(.81+.21*t+.035*sin(theta))
                color=color.lerp(Vector((.81,.80,.69)),.045*t*t)
                colors.append((*color,1))
        for row in range(steps):
            i=offset+row*sides
            for j in range(sides):
                k=(j+1)%sides
                faces.append((i+j,i+sides+j,i+sides+k,i+k))
        faces.extend((tuple(offset+i for i in range(sides)),
                      tuple(offset+steps*sides+i for i in reversed(range(sides)))))
        indices=range(offset,len(verts))
        for group,weight in influences:
            assignment[obj.vertex_groups[group].name].append((indices,weight/summed))
    locks=mesh(label,verts,faces,[mat],{name:groups for name,groups in assignment.items() if groups})
    attr=painted_surface(locks.data,mat)
    for i,color in enumerate(colors):
        attr.data[i].color=color

def add_fur_locks():
    mat=material("Tapered coat locks",(1,1,1))
    shader=mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.79
    shader.inputs["Sheen Weight"].default_value=.34
    cheek=[]
    chest=[]
    for side in (-1,1):
        for start,end,width,arch in (
            ((.427,2.023),(.636,1.977),.032,.024),
            ((.466,1.968),(.661,1.913),.026,.029),
            ((.413,1.914),(.580,1.836),.026,.019),
            ((.374,1.861),(.519,1.796),.019,.021),
        ):
            cheek.append(((side*start[0],start[1]),(side*end[0],end[1]),width,arch))
        for start,end,width,arch in (
            ((.136,1.486),(.248,1.288),.043,.023),
            ((.114,1.389),(.217,1.172),.036,.021),
            ((.089,1.291),(.168,1.112),.033,.023),
            ((.079,1.181),(.126,.971),.032,.026),
        ):
            chest.append(((side*start[0],start[1]),(side*end[0],end[1]),width,arch))
    chest.extend((((-.029,1.315),(.013,1.047),.034,.024),((.021,1.176),(0,.943),.026,.031)))
    groom_surface(bpy.data.objects["Rune head"],"Combed cheek coat",cheek,.023,mat)
    groom_surface(bpy.data.objects["Rune body"],"Combed chest coat",chest,.021,mat)

def connect_head_and_neck():
    head=bpy.data.objects["Rune head"]
    body=bpy.data.objects["Rune body"]
    nape=ell("Nape transition",(0,-.266,1.65),(.255,.239,.327),blue,"Chest",(.20,0,0))
    sources=[body,head,nape]
    bones=sorted({group.name for part in sources for group in part.vertex_groups})
    bone_columns={name:i for i,name in enumerate(bones)}
    verts,faces,triangles,colors,skin=[],[],[],[],[]
    for part in sources:
        offset=len(verts)
        verts.extend(part.matrix_world @ v.co for v in part.data.vertices)
        faces.extend(tuple(offset+i for i in p.vertices) for p in part.data.polygons)
        part.data.calc_loop_triangles()
        triangles.extend(tuple(offset+i for i in t.vertices) for t in part.data.loop_triangles)
        pigment=part.data.color_attributes.get("Surface Color")
        for vertex in part.data.vertices:
            color=pigment.data[vertex.index].color if pigment else blue.diffuse_color
            colors.append(tuple(color))
            weights=np.zeros(len(bones),dtype="f4")
            for group in vertex.groups:
                name=part.vertex_groups[group.group].name
                weights[bone_columns[name]]=group.weight
            skin.append(weights)
    lookup=BVHTree.FromPolygons(verts,triangles,all_triangles=True)
    source_data=np.column_stack((colors,skin))
    coat=merge_skin("Rune coat",verts,faces,.0107,9)
    group=coat.vertex_groups.new(name="Nape smoothing")
    for v in coat.data.vertices:
        x,y,z=v.co
        region=smoothstep(1.35,1.53,z)*(1-smoothstep(1.80,2.00,z))
        region*=smoothstep(-.64,-.35,y)*(1-smoothstep(.29,.44,abs(x)))
        if region>0:
            group.add([v.index],region,"REPLACE")
    modifier=coat.modifiers.new("Nape contour blend","SMOOTH")
    modifier.vertex_group=group.name
    modifier.factor=.92
    modifier.iterations=52
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    group=coat.vertex_groups.get("Nape smoothing")
    if group is not None:
        coat.vertex_groups.remove(group)
    data=coat.data
    output=np.zeros((len(data.vertices),source_data.shape[1]),dtype="f4")
    for v in data.vertices:
        hit,_,triangle,_=lookup.find_nearest(v.co)
        a,b,c=triangles[triangle]
        u,v_axis=verts[b]-verts[a],verts[c]-verts[a]
        delta=hit-verts[a]
        uu,uv,vv=u.dot(u),u.dot(v_axis),v_axis.dot(v_axis)
        det=uu*vv-uv*uv
        if det<=1e-16:
            output[v.index]=source_data[a]
            continue
        t=(vv*delta.dot(u)-uv*delta.dot(v_axis))/det
        s=(uu*delta.dot(v_axis)-uv*delta.dot(u))/det
        output[v.index]=(1-t-s)*source_data[a]+t*source_data[b]+s*source_data[c]

    # Spread the articulated neck transition across the new bridge while preserving
    # the jaw, nose, foreleg, and tail weights transferred from their source meshes.
    values=output[:,4:]
    for v in data.vertices:
        x,y,z=v.co
        throat=smoothstep(1.30,1.52,z)*(1-smoothstep(1.86,2.04,z))
        throat*=smoothstep(-.66,-.39,y)*(1-smoothstep(.28,.46,abs(x)))
        head_weight=smoothstep(1.49,1.92,z)
        if throat:
            value=values[v.index]
            value*=1-throat
            value[bone_columns["Head"]]+=throat*head_weight
            value[bone_columns["Chest"]]+=throat*(1-head_weight)
    np.put_along_axis(values,np.argsort(values,axis=1)[:,:-4],0,axis=1)
    np.maximum(values,0,out=values)
    values/=values.sum(axis=1,keepdims=True)
    groups={
        name:[([i],float(value)) for i,value in enumerate(values[:,column]) if value>0]
        for column,name in enumerate(bones)
    }
    # A shallow sole pad widens the three support contacts without shifting the claws.
    supports=[bone_columns[g] for g in ("Front paw.L","Front paw.R","Hock.L","Hock.R")]
    for v in data.vertices:
        if v.co.z<GROUND_LEVEL+.03 and sum(values[v.index,j] for j in supports)>.79:
            height=max(0,v.co.z-GROUND_LEVEL)
            v.co.z=GROUND_LEVEL+height*smoothstep(0,.030,height)
    data.update()
    bind(coat,groups)
    paint=coat_surface(data,"Cobalt coat")
    paint.data.foreach_set("color",np.ascontiguousarray(np.clip(output[:,:4],0,1)).ravel())
    for part in sources:
        bpy.data.objects.remove(part,do_unlink=True)

def polish_eyes():
    iris=material("Amber iris with radial pigment",(1,1,1))
    shader=iris.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.33
    shader.inputs["Coat Weight"].default_value=.28
    shader.inputs["Coat Roughness"].default_value=.18
    shader.inputs["Emission Color"].default_value=(.85,.26,.02,1)
    shader.inputs["Emission Strength"].default_value=.065
    honey=Vector((.98,.56,.101))
    amber=Vector((.56,.155,.017))
    umber=Vector((.32,.063,.013))
    eyelid=material("Soft blue eyelid",(1,1,1))
    eyelid.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value=.71
    for side in ("L","R"):
        eye=bpy.data.objects["Amber eye."+side]
        colors=painted_surface(eye.data,iris)
        for vertex in eye.data.vertices:
            x,_,z=vertex.co
            u=(abs(x)-.285)/.119
            v=(z-2.152-u*.026)/.078
            theta=math.atan2(v,u)
            radius=math.hypot(u,v)
            fibers=.74+.12*sin(37*theta+3.3*radius)+.09*sin(57*theta+sin(4*theta))
            rim=smoothstep(.68,1.09,radius)
            upper=smoothstep(.05,.88,v)
            warmth=smoothstep(.18,.73,radius)*(1-smoothstep(.58,1.06,radius))
            color=honey.lerp(amber,.77*rim+.15*upper)
            color=color.lerp(umber,.25*upper*rim)
            color*=.73+.28*fibers+.11*warmth*(1-upper)
            colors.data[vertex.index].color=(*color,1)
        rim_obj=bpy.data.objects["Almond eyelid."+side]
        colors=painted_surface(rim_obj.data,eyelid)
        for vertex in rim_obj.data.vertices:
            x,_,z=vertex.co
            u=(abs(x)-.297)/.180
            v=(z-2.152-.047*u)/.103
            lower=(1-smoothstep(-.72,-.19,v))*smoothstep(-.85,-.4,u)*(1-smoothstep(.46,.84,u))
            color=Vector((.010,.023,.053)).lerp(Vector((.044,.105,.245)),.62*lower)
            colors.data[vertex.index].color=(*color,1)

def wing_normal_texture(mat):
    """Create a tangent-space detail map in the shared membrane UV layout."""
    size=1024
    coords=np.linspace(0,1,size,dtype="f4")
    u,v=np.meshgrid(coords,coords)
    # Fine branching channels run down each web. Their strength fades into the spars.
    taper=np.maximum(0,np.sin(np.pi*v))*np.maximum(0,np.sin(np.pi*u))**.58
    channels=np.zeros_like(u)
    for start,end,phase,amplitude in (
        (.16,.076,.7,.78),(.30,.344,1.7,.66),(.45,.55,2.5,.92),
        (.60,.66,3.2,.59),(.77,.904,4.6,.82),(.89,.955,5.4,.55),
    ):
        backbone=start+(end-start)*v+.021*np.sin(8*v+phase)*np.sin(np.pi*v)
        ridge=np.exp(-((u-backbone)/.006)**2)
        branch=backbone+.11*np.maximum(0,v-.38)**1.3
        tributary=np.exp(-((u-branch)/.004)**2)*np.minimum(1,np.maximum(0,(v-.38)*8))
        channels+=amplitude*(ridge+.51*tributary)
    fibrous=np.sin(2*np.pi*(u*37+.51*np.sin(v*11)))+.24*np.cos(2*np.pi*(u*64-v*10))
    creases=channels*.00094+fibrous*.00011
    height=taper*creases
    dv,du=np.gradient(height,coords,coords)
    normal=np.stack((-du,-dv,np.ones_like(u)),axis=-1)
    normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
    rgba=np.concatenate((normal*.5+.5,np.ones((size,size,1),dtype="f4")),axis=-1)
    image=bpy.data.images.new("Wing membrane detail normal",width=size,height=size,alpha=False)
    image.colorspace_settings.name="Non-Color"
    image.pixels.foreach_set(np.ascontiguousarray(rgba,dtype="f4").ravel())
    image.update()
    image.pack()

    nodes=mat.node_tree.nodes
    links=mat.node_tree.links
    web_uv=nodes.new("ShaderNodeUVMap")
    web_uv.uv_map="Membrane layout"
    lookup=nodes.new("ShaderNodeTexImage")
    lookup.image=image
    normal_input=nodes.new("ShaderNodeNormalMap")
    normal_input.uv_map=web_uv.uv_map
    normal_input.inputs["Strength"].default_value=.72
    shader=nodes.get("Principled BSDF")
    links.new(web_uv.outputs["UV"],lookup.inputs["Vector"])
    links.new(lookup.outputs["Color"],normal_input.inputs["Color"])
    links.new(normal_input.outputs["Normal"],shader.inputs["Normal"])

def polish_wing_webbing():
    web=material("Backlit orange wing membrane",(1,1,1))
    shader=web.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Emission Color"].default_value=(.94,.223,.025,1)
    shader.inputs["Emission Strength"].default_value=.045
    shader.inputs["Roughness"].default_value=.52
    shader.inputs["Subsurface Weight"].default_value=.105
    shader.inputs["Subsurface Scale"].default_value=.047
    web["runeMembrane"]=.63
    wing_normal_texture(web)
    red=Vector((.46,.070,.014))
    gold=Vector((.95,.342,.035))
    for obj in bpy.context.scene.objects:
        if not obj.name.startswith("Wing web "):
            continue
        colors=painted_surface(obj.data,web)
        panel=int(obj.name.split()[2].split(".")[0])
        uv = obj.data.uv_layers["Membrane layout"].data
        layout={loop.vertex_index:uv[loop.index].uv.copy() for loop in obj.data.loops}
        for vertex in obj.data.vertices:
            x,y,z=vertex.co
            grain=noise.noise_vector(Vector((x*29,y*8,z*34)))[0]
            cloud=noise.noise_vector(Vector((x*5,y*5,z*11)))[0]
            across,span=layout[vertex.index]
            glow=1-smoothstep(1.41,1.93,z)
            color=red.lerp(gold,glow*(.92 if panel%2 else .76))*(1+.075*grain+.13*cloud)
            ridge=min(across,1-across)
            shadow=(1-smoothstep(.00,.155,ridge))*smoothstep(.11,.38,span)
            strand=sin(2*pi*(across*5+.33*span+.16*sin(span*7)))
            webbing=smoothstep(.68,1,strand)*sin(pi*span)*smoothstep(.03,.23,ridge)
            color=color*(1-.27*shadow-.085*webbing)
            colors.data[vertex.index].color=(*color,1)

def paint_ears():
    mat=material("Painted ear pinnae",(1,1,1))
    shader=mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.73
    shader.inputs["Sheen Weight"].default_value=.18
    deep=Vector((.018,.066,.190))
    blue_edge=Vector((.038,.139,.312))
    inner_blue=Vector((.049,.299,.57))
    inner_shade=Vector((.018,.076,.179))
    edge_count=EAR_EDGE_POINTS
    for side in ("L","R"):
        ear=bpy.data.objects["Rune ear."+side]
        colors=painted_surface(ear.data,mat)
        front_limit=EAR_RINGS*edge_count+1
        for vertex in ear.data.vertices:
            x,y,z=vertex.co
            grain=noise.noise_vector(Vector((x*59,y*27,z*37)))[0]
            height=smoothstep(2.27,2.89,z)
            color=deep.lerp(blue_edge,.28+.54*height)
            if vertex.index<front_limit:
                ring=vertex.index//edge_count
                inside=smoothstep(.18,.45,ring/EAR_RINGS+.016*grain)
                bowl=inner_shade.lerp(inner_blue,.26+.62*height+.09*grain)
                color=color.lerp(bowl,inside)
            colors.data[vertex.index].color=(*(color*(1+.1*grain)),1)

def finish_face_and_claws():
    nail=material("Slate claw keratin",(1,1,1))
    shader=nail.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.38
    root=Vector((.016,.034,.075))
    tip=Vector((.078,.142,.214))
    for obj in bpy.context.scene.objects:
        if " claw " not in obj.name:
            continue
        colors=painted_surface(obj.data,nail)
        ys=[v.co.y for v in obj.data.vertices]
        low,high=min(ys),max(ys)
        for vertex in obj.data.vertices:
            t=(high-vertex.co.y)/(high-low)
            ridge=noise.noise_vector(Vector((vertex.co.x*120,vertex.co.y*29,vertex.co.z*93)))[0]
            color=root.lerp(tip,smoothstep(.22,.97,t)*(.73+.12*ridge))
            colors.data[vertex.index].color=(*color,1)

    nose=bpy.data.objects["Nose"]
    skin=material("Textured blue nose leather",(1,1,1))
    shader=skin.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.31
    shader.inputs["Coat Weight"].default_value=.30
    shader.inputs["Coat Roughness"].default_value=.24
    colors=painted_surface(nose.data,skin)
    dark_blue=Vector((.007,.015,.029))
    lit_blue=Vector((.038,.077,.13))
    for vertex in nose.data.vertices:
        x,y,z=vertex.co
        pores=noise.noise_vector(vertex.co*145)[0]
        bridge=smoothstep(.002,.055,z)*(1-smoothstep(.012,.075,abs(x)))
        color=dark_blue.lerp(lit_blue,.16+.58*bridge)*(1+.20*pores)
        colors.data[vertex.index].color=(*color,1)

def finish_horns():
    keratin=material("Layered blue keratin",(1,1,1))
    shader=keratin.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value=.40
    shader.inputs["Specular IOR Level"].default_value=.43
    rings=round(HORN_RINGS*DETAIL_SCALE)
    deep=Vector((.009,.026,.079))
    crown=Vector((.042,.215,.438))
    ridge=Vector((.075,.325,.58))
    tip=Vector((.16,.35,.49))
    for side in ("L","R"):
        horn=bpy.data.objects["Swept horn."+side]
        colors=painted_surface(horn.data,keratin)
        last_ring=len(horn.data.vertices)//rings-1
        for v in horn.data.vertices:
            ring,sector=divmod(v.index,rings)
            t=ring/last_ring
            angle=2*pi*sector/rings
            phase=horn_phase(t,angle)
            bands=smoothstep(-.77,.62,cos(phase))
            color=deep.lerp(crown,.21+.75*bands)
            color=color.lerp(ridge,smoothstep(.91,1,cos(phase))*.32)
            color=color.lerp(tip,smoothstep(.68,1,t)*.72)
            grain=noise.noise_vector(Vector((14*cos(angle),14*sin(angle),t*16)))[0]
            colors.data[v.index].color=(*(color*(1+.10*grain)),1)

def finish_flames():
    outer=material("Ember to vermilion flame",(1,1,1))
    core=material("Gold flame core",(1,1,1))
    wisp=material("Blue flame edge",(1,1,1))
    for mat,emission,strength,layer in (
        (outer,(.96,.065,.006,1),.54,1),(core,(1,.52,.066,1),.74,2),
        (wisp,(.031,.31,1,1),.61,3),
    ):
        mat["runeFlame"]=layer
        mat.surface_render_method="BLENDED"
        shader=mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Emission Color"].default_value=emission
        shader.inputs["Emission Strength"].default_value=strength
        shader.inputs["Roughness"].default_value=.72
        shader.inputs["Specular IOR Level"].default_value=0
    pigments = {
        outer:(Vector((.49,.009,.001)),Vector((1,.24,.009))),
        core:(Vector((1,.20,.002)),Vector((1,.87,.25))),
        wisp:(Vector((.008,.08,.38)),Vector((.11,.71,1))),
    }
    for label,source,_ in flames:
        flame=bpy.data.objects[label]
        mat={orange:outer,yellow:core,light:wisp}[source]
        colors=painted_surface(flame.data,mat)
        shader=mat.node_tree.nodes.get("Principled BSDF")
        source_node=shader.inputs["Base Color"].links[0].from_node
        mat.node_tree.links.new(source_node.outputs["Alpha"],shader.inputs["Alpha"])
        z_values=[vertex.co.z for vertex in flame.data.vertices]
        bottom,top=min(z_values),max(z_values)
        low,high=pigments[mat]
        for vertex in flame.data.vertices:
            _,y,z=vertex.co
            t=(z-bottom)/(top-bottom)
            heat=smoothstep(.06,.51,t)
            thread=.08*sin(t*18+y*70)
            color=low.lerp(high,max(0,min(1,heat+thread)))
            alpha=(.78 if source==orange else .94 if source==yellow else .74)
            alpha*=.95-.55*smoothstep(.57,.995,t)
            colors.data[vertex.index].color=(*color,alpha)

continuous_body()
continuous_head()
add_fur_locks()
connect_head_and_neck()
polish_eyes()
polish_wing_webbing()
paint_ears()
finish_face_and_claws()
finish_horns()
finish_flames()

scene=bpy.context.scene
scene.render.fps=24
for b in rig.pose.bones:
    b.rotation_mode="XYZ"

# Both paws rest on the floor; the right contact releases during the greeting.
paw_contacts = {}
for side in ("L","R"):
    planted = bpy.data.objects.new("Planted front paw target."+side,None)
    bpy.context.collection.objects.link(planted)
    planted.matrix_world = rig.matrix_world @ arm.bones["Front paw."+side].matrix_local
    planted.empty_display_size = .065
    planted.hide_render = True
    planted.hide_set(True)
    forearm = rig.pose.bones["Forearm."+side]
    forearm.ik_stretch = 0.0
    rig.pose.bones["Foreleg."+side].ik_stretch = 0.0
    anchor = forearm.constraints.new("IK")
    anchor.name = "Keep support paw planted"
    anchor.target = planted
    anchor.chain_count = 2
    anchor.use_tail = True
    anchor.use_stretch = False
    orientation = rig.pose.bones["Front paw."+side].constraints.new("COPY_ROTATION")
    orientation.name = "Keep support paw aligned with ground"
    orientation.target = planted
    orientation.target_space = "WORLD"
    orientation.owner_space = "WORLD"
    contact = rig.pose.bones["Front paw."+side].constraints.new("COPY_LOCATION")
    contact.name = "Hold support paw contact"
    contact.target = planted
    contact.target_space = "WORLD"
    contact.owner_space = "WORLD"
    paw_contacts[side] = (anchor,orientation,contact)

def pose(frame, action_name):
    wave=action_name=="Greeting"
    stretch=action_name=="Stretch"
    t=2*pi*(frame-1)/96
    pulse=sin(t)
    def set_bone(name, rot=(0,0,0), scale=(1,1,1), loc=(0,0,0)):
        b=rig.pose.bones[name]
        b.rotation_euler=rot
        b.scale=scale
        b.location=loc
        for prop in ("rotation_euler","scale","location"):
            b.keyframe_insert(prop,frame=frame,group=name)
    phase=(frame-1)/96
    lift=smoothstep(.105,.445,phase)*(1-smoothstep(.61,.96,phase)) if stretch else 0
    breath=1+.012*pulse+.022*lift
    set_bone("Chest",(.032*pulse-.11*lift,0,0),(breath,breath,breath))
    attention=smoothstep(.12,.36,phase)*(1-smoothstep(.58,.88,phase)) if wave else 0
    anticipation=sin(pi*min(1,phase/.22))**2 if wave else 0
    sniff=0
    if action_name=="Idle":
        sniff=.78*sin(pi*max(0,min(1,(phase-.455)/.087)))**2
        sniff+=.58*sin(pi*max(0,min(1,(phase-.554)/.074)))**2
    ear_flick=sin(pi*max(0,min(1,(phase-.69)/.12)))**2
    set_bone("Head",(-.034*pulse+.062*anticipation-.047*sniff+.16*lift,
                     .10*attention+.037*sniff,.083*attention+.028*sin(t)))
    set_bone("Jaw",(.011+.027*attention+.045*sniff,0,0))
    nose_offset=arm.bones["Nose"].matrix_local.to_3x3().inverted() @ Vector((0,-.012*sniff,.013*sniff))
    set_bone("Nose",(-.041*sniff,0,0),loc=nose_offset)
    for side,s in (("L",1),("R",-1)):
        span_phase=phase-(.026 if s<0 else 0)
        uncurl=smoothstep(.19,.53,span_phase)*(1-smoothstep(.65,.98,span_phase)) if stretch else 0
        set_bone("Wing."+side,((.05*sin(t+.5)+.39*lift)*s,.047*pulse-.14*lift*s,
                               (.102*attention-.12*lift)*s))
        set_bone("Wing tip."+side,((.063*sin(t+.9)-.27*uncurl)*s,.026*pulse-.15*uncurl*s,
                                   (.075*attention+.26*uncurl)*s))
        flick=ear_flick if s>0 else .23*ear_flick
        set_bone("Ear."+side,(.07*sin(t+s*.5)-.24*flick,.09*flick*s,.14*attention*s+.12*flick*s))
        blink=0
        blink_frames=(24,78) if wave else ((14,64,88) if stretch else (34,81))
        for hit in blink_frames:
            blink=max(blink,smoothstep(hit-3,hit,frame)*(1-smoothstep(hit,hit+4,frame)))
        set_bone("Eye."+side,scale=(1,1-.90*blink,1))
        for label,offset in (
            ("Iris",(.011*attention-.008*sniff,.16*blink,.007*attention+.009*sniff)),
            ("Brow",(.008*s*attention,0,.037*attention+.008*pulse-.015*blink+.021*sniff)),
        ):
            name=label+"."+side
            local=arm.bones[name].matrix_local.to_3x3().inverted() @ Vector(offset)
            set_bone(name,loc=local)
    for i,name in enumerate(tail_bones):
        set_bone(name,(.017*sin(t-i*.53)+.018*lift,0,.031*sin(t-i*.55)+.022*lift))
    set_bone("Flame",(.098*sin(t*3),.09*sin(t*2),.10*cos(t*3)),
             (1,1+.075*sin(t*3),1))
    set_bone("Foreleg.R",(-.32*attention,.09*attention*sin(t*4),-.13*attention))
    set_bone("Forearm.R",(-.36*attention,.17*attention*sin(t*4),-.09*attention))
    set_bone("Foreleg.L")
    set_bone("Forearm.L")
    set_bone("Front paw.L")
    set_bone("Front paw.R")
    for constraint in paw_contacts["R"]:
        constraint.influence=1-smoothstep(.04,.30,attention)
        constraint.keyframe_insert("influence",frame=frame)
    for side in ("L","R"):
        set_bone("Hock."+side)

for name in ("Idle","Greeting","Stretch"):
    beats={11,14,18,21,24,28,31,34,38,45,48,51,54,58,61,64,65,68,71,74,75,78,81,82,85,88,92}
    for frame in sorted(set(range(1,98,3))|beats):
        pose(frame,name)
    action=rig.animation_data.action
    action.name=name
    action.use_fake_user=True
    rig.animation_data.action=None
rig.animation_data.action=bpy.data.actions["Idle"]
scene.frame_start,scene.frame_end=1,97
scene.frame_set(1)

def point(obj, target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()

def coat_roughness_vertex_colors(obj):
    data=obj.data
    attr=data.color_attributes.new(name="Coat roughness bake",type="FLOAT_COLOR",domain="POINT")
    for vertex in data.vertices:
        x,y,z=vertex.co
        strands=noise.noise_vector(Vector((x*53,y*49,z*19)))[0]
        broad=noise.noise_vector(vertex.co*7)[0]
        crown=smoothstep(2.16,2.41,z)
        muzzle=smoothstep(.86,1.31,-y)*(1-smoothstep(1.96,2.08,z))
        face_roughness=.75+.074*crown-.196*muzzle
        chest=smoothstep(.22,.42,-y)*smoothstep(.92,1.47,z)
        foot=(1-smoothstep(.20,.45,z))*smoothstep(.18,.46,abs(x))
        body_roughness=.78+.075*chest-.15*foot
        face=smoothstep(1.62,1.89,z)
        value=face*face_roughness+(1-face)*body_roughness
        value=max(.42,min(.92,value+.069*strands+.055*broad))
        attr.data[vertex.index].color=(value,value,value,1)
    return attr

def bake_coat_channels(obj,mat):
    nodes=mat.node_tree.nodes
    links=mat.node_tree.links
    output=nodes.get("Material Output")
    shader=nodes.get("Principled BSDF")
    ambient=nodes.new("ShaderNodeAmbientOcclusion")
    ambient.inputs["Color"].default_value=(1,1,1,1)
    ambient.inputs["Distance"].default_value=.31
    ambient.samples=20
    attr=coat_roughness_vertex_colors(obj)
    source=nodes.new("ShaderNodeVertexColor")
    source.layer_name=attr.name
    channels=nodes.new("ShaderNodeCombineColor")
    channels.inputs["Blue"].default_value=0
    links.new(ambient.outputs["Color"],channels.inputs["Red"])
    links.new(source.outputs["Color"],channels.inputs["Green"])
    emission=nodes.new("ShaderNodeEmission")
    links.new(channels.outputs["Color"],emission.inputs["Color"])
    links.new(emission.outputs["Emission"],output.inputs["Surface"])

    image=bpy.data.images.new(obj.name+" contact and roughness",width=2048,height=2048,alpha=False)
    image.colorspace_settings.name="Non-Color"
    lookup=nodes.new("ShaderNodeTexImage")
    lookup.image=image
    lookup.label="Red: contact visibility · Green: fur roughness"
    nodes.active=lookup
    bpy.ops.object.bake(type="EMIT",margin=8)
    image.pack()

    links.new(shader.outputs["BSDF"],output.inputs["Surface"])
    for temporary in (ambient,source,channels,emission):
        nodes.remove(temporary)
    obj.data.color_attributes.remove(attr)
    separate=nodes.new("ShaderNodeSeparateColor")
    links.new(lookup.outputs["Color"],separate.inputs[0])
    links.new(separate.outputs["Green"],shader.inputs["Roughness"])
    group=bpy.data.node_groups.get("glTF Material Output")
    if group is None:
        group=bpy.data.node_groups.new("glTF Material Output","ShaderNodeTree")
        group.interface.new_socket(name="Occlusion",in_out="INPUT",socket_type="NodeSocketFloat")
    settings=nodes.new("ShaderNodeGroup")
    settings.node_tree=group
    links.new(separate.outputs["Red"],settings.inputs["Occlusion"])

def bake_coat_normals(scene):
    scene.cycles.samples=8
    for name in ("Rune coat",):
        obj=bpy.data.objects[name]
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active=obj
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(75),island_margin=.005)
        bpy.ops.object.mode_set(mode="OBJECT")

        mat=obj.data.materials[0]
        nodes=mat.node_tree.nodes
        links=mat.node_tree.links
        source=nodes.get("Bump")
        image=bpy.data.images.new(name+" coat normal",width=2048,height=2048,alpha=False)
        image.colorspace_settings.name="Non-Color"
        image_node=nodes.new("ShaderNodeTexImage")
        image_node.image=image
        nodes.active=image_node
        bpy.ops.object.bake(type="NORMAL",normal_space="TANGENT",margin=8)
        image.pack()
        normal=nodes.new("ShaderNodeNormalMap")
        normal.uv_map=obj.data.uv_layers.active.name
        links.new(image_node.outputs["Color"],normal.inputs["Color"])
        links.new(normal.outputs["Normal"],nodes.get("Principled BSDF").inputs["Normal"])
        for old in (source,nodes.get("Texture Coordinate"),nodes.get("Vector Math"),nodes.get("Noise Texture")):
            if old:
                nodes.remove(old)
        bake_coat_channels(obj,mat)

bpy.ops.object.camera_add(location=(4.25,-7.8,3.52))
cam=bpy.context.object
point(cam,(.02,0,1.55))
cam.data.type="ORTHO"
cam.data.ortho_scale=4.56
scene.camera=cam
for label,loc,power,color,size in [
    ("Key",(-3,-4,5.5),490,(1,.89,.75),3.5),("Fill",(4,-4,3),180,(.55,.73,1),5),
    ("Rim",(1,2.7,4.4),660,(.48,.72,1),2.7),("Warm wing bounce",(-3,1.5,2),85,(1,.42,.2),2.4),
]:
    bpy.ops.object.light_add(type="AREA",location=loc)
    obj=bpy.context.object
    obj.name=label
    obj.data.energy,obj.data.color,obj.data.shape,obj.data.size=power,color,"DISK",size
    point(obj,(0,0,1.45))
bpy.ops.object.light_add(type="POINT")
flame_light=bpy.context.object
flame_light.name="Moving tail firelight"
flame_light.parent=rig
flame_light.parent_type="BONE"
flame_light.parent_bone="Flame"
bpy.context.view_layer.update()
flame_light.matrix_world.translation=Vector(tail[-1])+Vector((.12,.05,.20))
flame_light.data.energy=6.4
flame_light.data.color=(1,.27,.065)
flame_light.data.shadow_soft_size=.15
scene.world=bpy.data.worlds.new("Studio")
scene.world.color=(.22,.22,.22)
scene.render.engine="CYCLES"
bake_coat_normals(scene)
scene.cycles.samples=48
scene.cycles.use_denoising=True
scene.render.film_transparent=True
scene.render.image_settings.file_format="PNG"
scene.render.image_settings.color_mode="RGBA"
scene.view_settings.view_transform="Standard"
scene.render.resolution_x=scene.render.resolution_y=1440
scene.render.resolution_percentage=100
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active=rig
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=="VIEW_3D":
            area.spaces.active.region_3d.view_perspective="CAMERA"
            area.spaces.active.shading.color_type="MATERIAL"
            area.spaces.active.overlay.show_overlays=False

def export_glb(name,vertex_color="MATERIAL"):
    bpy.ops.export_scene.gltf(filepath=str(OUT/name),export_format="GLB",
                             use_selection=True,export_animation_mode="ACTIONS",export_force_sampling=True,export_tangents=True,
                             export_vertex_color=vertex_color,export_extras=True)

def compact_ratio(obj):
    name=obj.name
    if name=="Rune coat":
        return .126
    if name.startswith(("Wing web ","Wing hem ")):
        return .34
    if name.startswith(("Wing spar ","Wing hook.","Combed ")):
        return .49
    if name.startswith(("Rune ear.","Swept horn.","Smile.","Almond eyelid.","Amber eye.")):
        return .59
    return .48

def combine_compact_surfaces(copies):
    """Join export copies with a common UV name and the same armature binding."""
    renamed={}
    for obj in copies:
        layer=obj.data.uv_layers.active
        if layer is not None:
            layer.name="Rune UV"
        colors=obj.data.color_attributes.get("Surface Color")
        if colors is None:
            colors=obj.data.color_attributes.new(name="Surface Color",type="FLOAT_COLOR",domain="POINT")
            colors.data.foreach_set("color",[1.0]*(4*len(colors.data)))
        obj.data.color_attributes.active_color=colors
        for mat in obj.data.materials:
            if mat is None or not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type in {"UVMAP","NORMAL_MAP"} and node.uv_map and node not in renamed:
                    renamed[node]=node.uv_map
                    node.uv_map="Rune UV"
    coat=next(obj for obj in copies if obj.name.startswith("Rune coat"))
    bpy.context.view_layer.objects.active=coat
    bpy.ops.object.join()
    triangles=coat.modifiers.new("Tangent-safe caps","TRIANGULATE")
    triangles.min_vertices=5
    bpy.ops.object.modifier_move_up(modifier=triangles.name)
    bpy.ops.object.modifier_apply(modifier=triangles.name)
    coat.name="Rune Compact"
    return coat,renamed

def export_lod(filename, reductions, combine=False):
    copies=[]
    for high,ratio in reductions:
        low=high.copy()
        low.data=high.data.copy()
        bpy.context.collection.objects.link(low)
        copies.append(low)
        high.select_set(False)
        low.select_set(True)
        bpy.context.view_layer.objects.active=low
        reduce=low.modifiers.new("Desktop mesh reduction","DECIMATE")
        reduce.ratio=ratio
        bpy.ops.object.modifier_move_up(modifier=reduce.name)
        bpy.ops.object.modifier_apply(modifier=reduce.name)
    renamed={}
    if combine:
        compact,renamed=combine_compact_surfaces(copies)
        copies=[compact]
    try:
        export_glb(filename,vertex_color="ACTIVE" if combine else "MATERIAL")
    finally:
        for node,name in renamed.items():
            node.uv_map=name
        for copy in copies:
            bpy.data.objects.remove(copy,do_unlink=True)
        for high,_ in reductions:
            high.select_set(True)

def export_desktop_lods():
    objects=[obj for obj in bpy.context.selected_objects if obj.type=="MESH"]
    export_lod("Rune-desktop.glb",[(bpy.data.objects["Rune coat"],.325)])
    export_lod("Rune-compact.glb",[(obj,compact_ratio(obj)) for obj in objects],combine=True)

def render_studio_portrait():
    """Render the rig itself on a neutral stage after exporting the portable assets."""
    scene.frame_set(43)
    scene.render.film_transparent=False
    scene.render.resolution_x=scene.render.resolution_y=1640
    scene.render.image_settings.color_mode="RGB"
    scene.cycles.samples=64
    scene.view_settings.view_transform="AgX"
    scene.view_settings.look="AgX - Medium High Contrast"
    scene.view_settings.exposure=.38
    cam.location=(4.64,-8.20,3.47)
    cam.data.type="PERSP"
    cam.data.lens=71
    point(cam,(.045,-.04,1.60))

    stage=material("Studio slate",(.049,.060,.078))
    stage_shader=stage.node_tree.nodes.get("Principled BSDF")
    stage_shader.inputs["Roughness"].default_value=.81
    back=Vector((-cam.location.x,-cam.location.y,0)).normalized()
    lateral=Vector((-back.y,back.x,0))
    floor=GROUND_LEVEL-.12
    profile=[(-50,floor)]
    for index in range(25):
        angle=(pi/2)*index/24
        profile.append((4.3+3.2*sin(angle),floor+3.2*(1-cos(angle))))
    profile.append((7.5,25))
    vertices=[tuple(back*distance+lateral*side+Vector((0,0,height)))
              for distance,height in profile for side in (-55,55)]
    faces=[(i,i+2,i+3,i+1) for i in range(0,len(vertices)-2,2)]
    backdrop=bpy.data.meshes.new("Swept studio backdrop")
    backdrop.from_pydata(vertices,[],faces)
    backdrop.materials.append(stage)
    cyclorama=bpy.data.objects.new("Swept studio backdrop",backdrop)
    bpy.context.collection.objects.link(cyclorama)
    for poly in backdrop.polygons:
        poly.use_smooth=True
    bpy.ops.mesh.primitive_cylinder_add(vertices=144,radius=1.44,depth=.12,location=(.035,-.13,GROUND_LEVEL-.06))
    plinth=bpy.context.object
    plinth.name="Studio plinth"
    plinth.data.materials.append(stage)
    bevel=plinth.modifiers.new("Soft chamfer","BEVEL")
    bevel.width=.052
    bevel.segments=4
    for p in plinth.data.polygons:
        p.use_smooth=len(p.vertices)==4
    plinth.modifiers.new("Studio edge normals","WEIGHTED_NORMAL")

    bpy.data.objects["Key"].data.energy=575
    bpy.data.objects["Fill"].data.energy=156
    bpy.data.objects["Rim"].data.energy=845
    bpy.data.objects["Warm wing bounce"].data.energy=155
    scene.world.color=(.115,.127,.16)
    scene.render.filepath=str(OUT/"Rune-Studio.png")
    bpy.ops.render.render(write_still=True)

if "--check-render" in sys.argv:
    scene.render.filepath=str(OUT.parent.parent/"work"/"preview.png")
    bpy.ops.render.render(write_still=True)
else:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Rune.blend"))
    for obj in bpy.context.scene.objects:
        obj.select_set(obj.type in {"MESH","ARMATURE"})
    export_glb("Rune.glb")
    scene.render.filepath=str(OUT/"Rune.png")
    bpy.ops.render.render(write_still=True)
    export_desktop_lods()
    render_studio_portrait()
