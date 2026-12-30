# SPDX-License-Identifier: Apache-2.0
"""Portable Blender scene export for live and file-backed Cycles XML inputs.
Read-only. The exporter evaluates mesh modifiers and triangulates flat and smooth surfaces.
The static collection path expands evaluated mesh placements at scene synchronization.
It does not trace rays or precompute shading. Unsupported features fail explicitly.
"""
import bpy,math,struct,hashlib,json
from pathlib import Path
from mathutils import Matrix,Vector
from array import array
import sys
_single=struct.Struct('<f')
def _round32(value):
    return _single.unpack(_single.pack(value))[0]
class _F32(float):
    # Force the rounding points used for camera and light transforms.
    def __new__(cls,x):return float.__new__(cls,_round32(x))
    def __mul__(self,x):return _F32(float(self)*float(x))
    def __truediv__(self,x):return _F32(float(self)/float(x))
    def __sub__(self,x):return _F32(float(self)-float(x))
    def __add__(self,x):return _F32(float(self)+float(x))
    def __neg__(self):return _F32(-float(self))

def require(ok,why):
    if not ok:raise ValueError(why)
def number(f):
    require(math.isfinite(f),'Nonfinite scene value')
    return format(float(f),'.9g')
def vec(v):return ' '.join(number(x)for x in v)
def input_value(node,socket):
    pin=node.inputs[socket]
    require(not pin.is_linked,'Unsupported link to '+node.name+'.'+socket)
    return pin.default_value
def color(v):
    require(all(0<=f<=4096 for f in v[:3]),'RGB outside supported domain')
    return vec(v[:3])
def finish(tree,tag):
    require(tree is not None,'Missing node tree')
    out=next((n for n in tree.nodes if n.type==tag and n.is_active_output),None)
    require(out and out.inputs['Surface'].is_linked,'No connected surface output')
    for key in ['Volume','Displacement']:
        require(key not in out.inputs or not out.inputs[key].is_linked,'Unsupported '+key)
    return out.inputs['Surface'].links[0].from_node
def vector_graph129(pin,w=None):
    """Keep connections to Geometry outputs and scalar dot products live until SVM execution."""
    ops={'ADD','SUBTRACT','MULTIPLY','CROSS_PRODUCT','SCALE','DOT_PRODUCT'}
    geometry={'Position':'position','Normal':'normal','True Normal':'true_normal','Incoming':'incoming','Parametric':'parametric'}
    nodes=[];links=[];seen={};visiting=set()
    use_uv=False
    def wire(dst,want_scalar=False):
        nonlocal use_uv
        require(len(dst.links)==1 and dst.links[0].is_valid,'Expected one active input')
        line=dst.links[0];src=line.from_node
        require(not src.mute and not getattr(line,'is_muted',False),'Muted vector input')
        port=line.from_socket.name
        if src.type in ('TEX_COORD','UVMAP'):
            require(not want_scalar and port=='UV' and not getattr(src,'from_instancer',False),'Only the current mesh UV output is supported')
            require(src.type!='UVMAP' or not src.uv_map,'Named UV maps need separate attribute resolution')
            use_uv=True
            return 'tc uv'
        if src.type=='NEW_GEOMETRY':
            require(not want_scalar and port in geometry,'Unsupported geometry output')
            return 'geo '+geometry[port]
        require(src.type=='VECT_MATH' and src.operation in ops,'Unsupported vector function')
        is_dot=src.operation=='DOT_PRODUCT'
        require(is_dot==want_scalar and port==('Value' if is_dot else 'Vector'),'No implicit vector conversion')
        key=src.as_pointer()
        if key in seen:return seen[key]
        require(key not in visiting and len(visiting)+len(nodes)<8,'Cyclic or excessive vector graph')
        visiting.add(key)
        active=[0,3] if src.operation=='SCALE' else [0,1]
        labels=['vector1','vector2','vector3','scale']
        refs=[]
        params=['0 0 0','0 0 0','0 0 0','1']
        for i in active:
            inp=src.inputs[i]
            if inp.is_linked:refs.append((wire(inp,i==3),labels[i]))
            else:
                v=[inp.default_value] if i==3 else list(inp.default_value)
                require(all(-4096<=j<=4096 for j in v),'Vector constant outside supported range')
                params[i]=vec(v)
        require(refs,'Constant-only vector operation')
        name='v'+str(len(nodes))
        nodes.append(f'<vector_math name="{name}" type="{src.operation.lower()}" vector1="{params[0]}" vector2="{params[1]}" scale="{params[3]}"/>')
        for source,dest in refs:links.append(f'<connect from="{source}" to="{name} {dest}"/>')
        visiting.remove(key)
        seen[key]=name+(' value' if is_dot else ' vector')
        return seen[key]
    # Cycles still loads Vector for 1D, but uses only W. Position is a live, unused value.
    end=wire(pin) if pin is not None else 'geo position'
    extra=''
    if w is not None and w.is_linked:
        source=wire(w,True)
        extra=f'<connect from="{source}" to="noise w"/>'
    if use_uv:nodes.insert(0,'<texture_coordinate name="tc"/>')
    return ''.join(nodes),''.join(links)+f'<connect from="{end}" to="checker vector"/>'+extra
def math_graph124(rough,tex):
    """Serialize a topologically sorted scalar graph. Keep all shading on the device."""
    supported={'ADD','SUBTRACT','MULTIPLY','DIVIDE','MINIMUM','MAXIMUM','GREATER_THAN','LESS_THAN','ABSOLUTE','MULTIPLY_ADD','ROUND','FLOOR','CEIL','FRACT','SIGN','RADIANS','DEGREES','TRUNC','COMPARE'}
    nodes=[];links=[];history={};visiting=set()
    def visit(pin):
        require(len(pin.links)==1 and pin.links[0].is_valid,'Expected one active input')
        link=pin.links[0];src=link.from_node
        uid=getattr(link.from_socket,'identifier',link.from_socket.name)
        if src==tex:
            require(uid==('Alpha' if tex.type=='TEX_IMAGE' else 'Fac'),'Expected the active texture factor')
            return 'checker fac'
        require(src.type=='MATH' and not src.mute and uid=='Value' and not src.use_clamp,'Expected unclamped scalar math')
        key=src.as_pointer()
        if key in history:return history[key]
        require(key not in visiting and len(visiting)+len(nodes)<8,'Math cycle or more than eight nodes')
        require(src.operation in supported,'Unsupported Math operation '+src.operation)
        visiting.add(key)
        count=1 if src.operation in ('ABSOLUTE','ROUND','FLOOR','CEIL','FRACT','SIGN','RADIANS','DEGREES','TRUNC') else 3 if src.operation in ('MULTIPLY_ADD','COMPARE') else 2
        values=[];ins=[]
        for i in range(3):
            arg=src.inputs[i]
            if arg.is_linked:
                require(i<count,'Link on inactive socket')
                ins.append((visit(arg),i+1));values.append('0')
            else:
                v=arg.default_value if i<count else 0.
                require(-4096<=v<=4096,'Math constant outside supported domain')
                values.append(number(v))
        require(ins,'Expected a dynamic input to each math node')
        kind='fraction' if src.operation=='FRACT' else src.operation.lower()
        name='calc'+str(len(nodes))
        nodes.append(f'<math name="{name}" type="{kind}" value1="{values[0]}" value2="{values[1]}" value3="{values[2]}"/>')
        links.extend(f'<connect from="{source}" to="{name} value{i}"/>' for source,i in ins)
        visiting.remove(key)
        history[key]=name+' value'
        return history[key]
    end=visit(rough)
    return ''.join(nodes),''.join(links)+f'<connect from="{end}" to="bs roughness"/>'
def principled400(s):
    require(not s.mute and s.distribution=='MULTI_GGX','Expected multi-scatter GGX')
    for pin in s.inputs:
        if pin.name!='Base Color':
            require(not pin.is_linked,'Unsupported Principled link '+pin.name)
    for k in ('Diffuse Roughness','Anisotropic','Transmission Weight','Sheen Weight','Coat Weight',
              'Subsurface Weight','Thin Film Thickness','Emission Strength'):
        require(input_value(s,k)==0,'Unsupported Principled parameter '+k)
    require(input_value(s,'Alpha')==1 and input_value(s,'Specular IOR Level')==.5 and
            tuple(input_value(s,'Specular Tint'))[:3]==(1.,1.,1.),'Unsupported Principled specular tint, alpha or level')
    metal=input_value(s,'Metallic');rough=input_value(s,'Roughness');ior=input_value(s,'IOR')
    require(0<=metal<=1 and .035<=rough<=1 and 1.01<=ior<=4,'Principled values out of range')
    return (f'<principled_bsdf name="bs" metallic="{number(metal)}" roughness="{number(rough)}" '
            f'ior="{number(ior)}" distribution="multi_ggx"')
def _node_tree(data):
    # Blender 4.5 can keep a hidden tree while the material uses its color.
    if bpy.app.version[:2] < (5,0) and not data.use_nodes:
        return None
    return data.node_tree

def _plain_surface(key, rgb, principled):
    value=color(rgb)
    if principled:
        node=(f'<principled_bsdf name="bs" metallic="0" roughness="0.5" '
              f'ior="1.5" distribution="multi_ggx" base_color="{value}"/>')
    else:
        node=f'<diffuse_bsdf name="bs" color="{value}" roughness="0"/>'
    return f'<shader name="{key}">'+node+'<connect from="bs bsdf" to="output surface"/></shader>'

def material(m,key):
    if m is None:
        # scene/shader.cpp ShaderManager::add_default differs between 4.5 and 5.1.
        version=bpy.app.version[:2]
        require(version in ((4,5),(5,1)),'Unverified default material for this Blender version')
        return _plain_surface(key,(_round32(.8),)*3,version==(5,1))
    if _node_tree(m) is None:
        # BlenderSync::sync_materials creates a Diffuse node for existing
        # materials without a node tree, even on the 5.1 path.
        return _plain_surface(key,m.diffuse_color,False)
    s=finish(m.node_tree,'OUTPUT_MATERIAL')
    if s.type=='BSDF_PRINCIPLED':
        require(m.cycles.use_bump_map_correction,'Expected standard normal correction')
        return branch368(s,key,True)
    if s.type not in ('MIX_SHADER','ADD_SHADER'):
        return branch368(s,key)
    # Postorder, with the actual upstream node and socket names. The two
    # input links stay ordered even if the texture weight folds to zero.
    import xml.etree.ElementTree as ET
    shader=ET.Element('shader',name=key)
    count=0
    def visit(s,depth):
        nonlocal count
        require(depth<=5 and count<11 and not s.mute,'Invalid or oversized closure tree')
        join=s.type in ('ADD_SHADER','MIX_SHADER')
        if join:
            pins=[p for p in s.inputs if p.type=='SHADER']
            require(len(pins)==2 and all(len(p.links)==1 for p in pins),'Two linked shaders required')
            children=[visit(p.links[0].from_node,depth+1) for p in pins]
        prefix='mx%d_'%count
        count+=1
        require(count<=11,'At most six surface closures')
        name=prefix+'bs'
        if join and s.type=='ADD_SHADER':
            ET.SubElement(shader,'add_closure',name=name)
        elif join and not s.inputs['Fac'].is_linked:
            f=input_value(s,'Fac')
            require(0<=f<=1,'Mix factor must be in the unit interval')
            ET.SubElement(shader,'mix_closure',name=name,fac=number(f))
        else:
            sub=ET.fromstring(branch368(s,key))
            for n in sub:
                if n.get('to')=='output surface':continue
                for prop in ('name','from','to'):
                    if prop in n.attrib:n.set(prop,prefix+n.get(prop))
                shader.append(n)
        if join:
            for j,port in enumerate(children):
                ET.SubElement(shader,'connect',{'from':port,'to':name+' closure'+str(j+1)})
        return name+(' closure' if join else ' bsdf')
    last=visit(s,0)
    ET.SubElement(shader,'connect',{'from':last,'to':'output surface'})
    return ET.tostring(shader,encoding='unicode')
def branch368(s,key,principled=False):
    factor=s.type=='MIX_SHADER'
    thin=s.type=='BSDF_TRANSLUCENT' 
    require(principled or factor or thin or s.type=='BSDF_DIFFUSE','Expected Diffuse or Translucent BSDF')
    require(not s.mute and (factor or not s.inputs['Normal'].is_linked),'Unsupported normal link or muted surface')
    if principled:spec=principled400(s)
    pin=s.inputs['Base Color' if principled else 'Fac' if factor else 'Color']
    if pin.is_linked:
        color_link=pin.links[0]
        tex=color_link.from_node
        ramp_node=None
        if not factor and tex.type=='VALTORGB':
            ramp_node=tex
            require(not tex.mute and color_link.from_socket.name=='Color','Expected Color Ramp Color output')
            require(tex.inputs['Fac'].is_linked,'Color Ramp requires explicit Fac')
            fac=tex.inputs['Fac'].links[0]
            require(fac.from_socket.identifier==('Alpha' if fac.from_node.type=='TEX_IMAGE' else 'Fac'),'Expected scalar texture output')
            tex=fac.from_node
        require(tex.type in {'TEX_IMAGE','TEX_CHECKER','TEX_GRADIENT','TEX_NOISE'} and not tex.mute and color_link.from_socket.identifier==(('Alpha' if tex.type=='TEX_IMAGE' else 'Fac') if factor else 'Color'),'Expected Image, Checker, Gradient or Noise color')
        dim=tex.noise_dimensions if tex.type=='TEX_NOISE' else ''
        vector=next((i for i in tex.inputs if i.identifier=='Vector'),None) if dim=='1D' else tex.inputs['Vector']
        require(dim=='1D' or tex.type=='TEX_IMAGE' or vector.is_linked,'Explicit Vector required')
        require(dim!='1D' or vector is None or not vector.is_linked,'Inactive noise Vector must be unlinked')
        if tex.type=='TEX_IMAGE' and not vector.is_linked:
            vectors,vlinks='<texture_coordinate name="tc"/>','<connect from="tc uv" to="checker vector"/>'
        else:vectors,vlinks=vector_graph129(None if dim=='1D' else vector,tex.inputs['W'] if dim in ('1D','4D') else None)
        mapping=getattr(tex,'texture_mapping',None)
        if mapping is not None:
            require(tuple(mapping.translation)==(0.,0.,0.) and tuple(mapping.rotation)==(0.,0.,0.) and tuple(mapping.scale)==(1.,1.,1.) and
                    (mapping.mapping_x,mapping.mapping_y,mapping.mapping_z)==('X','Y','Z') and not mapping.use_min and not mapping.use_max,'Nonidentity texture mapping')
        ramp=getattr(tex,'color_mapping',None)
        require(not getattr(ramp,'use_color_ramp',False),'Color ramp on texture is unsupported')
        if tex.type=='TEX_NOISE':
            require(dim in ('1D','2D','3D','4D'),'Invalid Noise dimensions')
            modes={'MULTIFRACTAL':'multifractal','FBM':'fBM','HYBRID_MULTIFRACTAL':'hybrid_multifractal',
                   'RIDGED_MULTIFRACTAL':'ridged_multifractal','HETERO_TERRAIN':'hetero_terrain'}
            require(tex.noise_type in modes,'Unsupported noise type')
            fields=['Scale','Detail','Roughness','Lacunarity','Offset','Gain','Distortion']
            ports={p.name:p for p in tex.inputs}
            require(all(pin in ports and not ports[pin].is_linked for pin in fields),'Expected uniform Noise parameters')
            values=[ports[pin].default_value for pin in fields]
            require(all(abs(x)<=1.e6 for x in values),'Nonfinite or oversized noise input')
            require(dim in ('1D','4D') or not ports['W'].is_linked,'Unsupported link on inactive noise W')
            if dim in ('1D','4D'):
                require(abs(ports['W'].default_value)<=1.e6,'Invalid W default')
                fields.append('W');values.append(ports['W'].default_value)
            props=' '.join(f'{pin.lower()}="{number(x)}"' for pin,x in zip(fields,values))
            norm='true' if tex.normalize else 'false'
            texture=f'<noise_texture name="noise" dimensions="{dim}" type="{modes[tex.noise_type]}" use_normalize="{norm}" {props}/>'
            vlinks=vlinks.replace('to="checker vector"','to="noise vector"')
            socket='noise'
        elif tex.type=='TEX_IMAGE':
            im=tex.image
            require(tex.projection=='FLAT','Flat image color required')
            require(im is not None and im.source in ('FILE','GENERATED') and im.type=='IMAGE' and not im.is_multiview,'Single image required')
            require(im.channels==4 and len(im.size)==2 and min(im.size)>0 and max(im.size)<=16384,'Expected RGBA pixels')
            w,h=map(int,im.size)
            space=im.colorspace_settings.name
            gamma=space=='sRGB' and not im.is_float
            require(gamma or space in {'Non-Color','Linear Rec.709','Linear','Raw'},'Unsupported image color space')
            require(w*h*(4 if gamma else 16)<=2097152 and len(im.pixels)==w*h*4,'Image exceeds inline limit')
            pixels=array('f',[0.0])*(w*h*4)
            require(pixels.itemsize==4,'Expected binary32 pixels')
            im.pixels.foreach_get(pixels)
            require(all(abs(x)<=65504 for x in pixels),'Invalid image pixels')
            require(all(0<=x<=1 for x in pixels[3::4]),'Expected alpha in unit interval')
            alpha={'STRAIGHT':'straight','PREMUL':'premul','CHANNEL_PACKED':'packed','NONE':'ignore'}.get(im.alpha_mode)
            require(alpha is not None,'Unknown image alpha mode')
            # Data images do not premultiply and do not request unassociation in Cycles.
            if space in {'Non-Color','Raw'} and alpha!='ignore':alpha='packed'
            require(gamma or im.is_float or alpha!='straight' or all(x==1 for x in pixels[3::4]),
                    'Straight linear byte alpha requires native byte storage')
            if gamma:
                lookup=[_round32(i/255.) for i in range(256)]
                q=array('B')
                for value in pixels:
                    n=round(_round32(value*255.))
                    require(0<=n<=255 and abs(lookup[n]-value)<1.e-6,'Expected byte image')
                    q.append(n)
                fmt='srgb8';pixels=q
            else:
                fmt='linear32'
                if sys.byteorder!='little':pixels.byteswap()
            interp={'Linear':0,'Closest':1,'Cubic':2,'Smart':3}.get(tex.interpolation,-1)
            ext={'REPEAT':0,'EXTEND':1,'CLIP':2,'MIRROR':3}.get(tex.extension,-1)
            require(interp>=0 and ext>=0,'Unsupported image filter')
            texture=f'<image_texture name="paint" sx="{w}" sy="{h}" filter="{interp}" border="{ext}" format="{fmt}" alpha="{alpha}" rgba="{pixels.tobytes().hex()}"/>'
            vlinks=vlinks.replace('to="checker vector"','to="paint vector"')
            socket='paint'
        elif tex.type=='TEX_GRADIENT':
            mode=tex.gradient_type.lower()
            require(mode in ('linear','quadratic','easing','diagonal','radial','quadratic_sphere','spherical'),'Unknown gradient')
            texture=f'<gradient_texture name="gradient" type="{mode}"/>'
            vlinks=vlinks.replace('to="checker vector"','to="gradient vector"')
            socket='gradient'
        else:
            c1=color(input_value(tex,'Color1'));c2=color(input_value(tex,'Color2'))
            scale=input_value(tex,'Scale')
            require(.0001<=scale<=10000,'Checker scale outside supported domain')
            texture=f'<checker_texture name="checker" color1="{c1}" color2="{c2}" scale="{number(scale)}"/>'
            socket='checker'
        scalar645="alpha" if tex.type=="TEX_IMAGE" else "fac"
        if factor:
            return (f'<shader name="{key}"><geometry name="geo"/>'+vectors+texture+'<mix_closure name="bs"/>'
                    +vlinks+f'<connect from="{socket} {scalar645}" to="bs fac"/></shader>')
        table='';color_wire=f'<connect from="{socket} color" to="bs color"/>'
        if ramp_node is not None:
            curve=ramp_node.color_ramp
            lut=[]
            for j in range(257):
                rgba=tuple(curve.evaluate(j/256.))
                require(all(0<=v<=4096 for v in rgba[:3])and 0<=rgba[3]<=1,'Color Ramp outside finite supported range')
                lut+=list(rgba)
            flag=int(curve.interpolation!='CONSTANT')
            table=f'<rgb_ramp name="ramp" interpolate="{flag}" table="{vec(lut)}"/>'
            color_wire=f'<connect from="{socket} {scalar645}" to="ramp fac"/><connect from="ramp color" to="bs color"/>'
        if principled:
            return (f'<shader name="{key}"><geometry name="geo"/>'+vectors+texture+table+spec+'/>'
                    +vlinks+color_wire.replace('to="bs color"','to="bs base_color"')
                    +'<connect from="bs bsdf" to="output surface"/></shader>')
        rough=None if thin else s.inputs['Roughness'];wire='';calc=''
        if thin:
            sigma=None
        elif rough.is_linked:
            calc,wire=math_graph124(rough,tex)
            wire=wire.replace('from="checker fac"',f'from="{socket} {scalar645}"')
            sigma='0'
        else:
            require(0<=rough.default_value<=1,'Unsupported roughness')
            sigma=number(rough.default_value)
        return (f'<shader name="{key}"><geometry name="geo"/>'
                +vectors+texture+table
                +calc+('<translucent_bsdf name="bs"/>' if thin else f'<diffuse_bsdf name="bs" roughness="{sigma}"/>')
                +vlinks+color_wire
                +wire+'<connect from="bs bsdf" to="output surface"/></shader>')
    if principled:
        value=color(input_value(s,'Base Color'))
        return (f'<shader name="{key}">'+spec+f' base_color="{value}"/>'
                +'<connect from="bs bsdf" to="output surface"/></shader>')
    if thin:
        value=color(input_value(s,'Color'))
        return f'<shader name="{key}"><translucent_bsdf name="bs" color="{value}"/><connect from="bs bsdf" to="output surface"/></shader>'
    require(0<=input_value(s,'Roughness')<=1 and not s.inputs['Normal'].is_linked,'Unsupported diffuse settings')
    value=color(input_value(s,'Color'));sigma=number(input_value(s,'Roughness'))
    return f'<shader name="{key}"><diffuse_bsdf name="bs" color="{value}" roughness="{sigma}"/><connect from="bs bsdf" to="output surface"/></shader>'
def reference_normal(v):
    # Cycles 5.1.2 desktop build. The normalized camera basis uses
    # an approximate reciprocal square root and one Newton step.
    f=_F32
    a=tuple(f(z) for z in v)
    x=f(sum(float(q)*float(q) for q in a))
    require(math.isfinite(x)and x>0,'Degenerate camera basis')
    bits=struct.unpack('<I',_single.pack(x))[0];e=(bits>>23)-1
    m=(2049+((bits>>12)&2046))<<(e&1)
    q=round(8192.*math.sqrt(2048./m))
    t=f(math.ldexp(q/8192.,63-(e>>1)))
    factor=(t*f(-.5))*(((x*t)*t)-f(3))
    return tuple(z*factor for z in a)
def bake(tr,v):
    x,y,z=v
    f=_round32
    return tuple(f(f(row[0]*x)+f(f(row[1]*y)+f(f(row[2]*z)+row[3]))) for row in (tr[0],tr[1],tr[2]))
def sampling_seed(scene):
    """Blender sync_integrator before the per-pattern seed conversion. Preserve all 32 bits in XML."""
    cy=scene.cycles
    require(0<=cy.seed<=2147483647,'Invalid base seed')
    if not cy.use_animated_seed:return cy.seed
    mask=0xffffffff
    def mix(frame):
        def step(x,y,k):
            return ((x^y)-((y<<k)|(y>>(32-k)))) & mask
        c=0xdeadbeef+8+13
        a=(c+frame)&mask
        b=(c+cy.seed)&mask
        c=step(c,b,14)
        a=step(a,c,11)
        b=step(b,a,25)
        c=step(c,b,16)
        a=step(a,c,4)
        b=step(b,a,14)
        return step(c,b,24)
    result=mix(scene.frame_current)
    sub=scene.frame_subframe
    require(-1<sub<1,'Animated seed requires a normalized subframe')
    if sub:
        # The scene stores a binary32 subframe. INT_MAX converts to exactly 2**31.
        result+=mix(int(sub*2147483648))
    return ((result+2147483648)&mask)-2147483648

def _encode(scene,deps):
    # Resolve against exactly the graph passed by the engine. Never request a
    # second evaluation during a live render.
    def resolve(obj):
        return obj if obj.is_evaluated else obj.evaluated_get(deps)
    require(scene.render.engine=='CYCLES','Select Cycles')
    r=scene.render;cy=scene.cycles;cam=scene.camera
    require(cam is not None and cam.data.type in ('PERSP','ORTHO'),'Perspective or orthographic camera required')
    ortho=cam.data.type=='ORTHO'
    require(not r.use_motion_blur and not r.use_border and not (r.film_transparent and cy.film_transparent_glass),'Unsupported camera settings')
    alpha_attr=' transparent="true"' if r.film_transparent else ""
    require(not cy.use_denoising, 'Denoising has no independent device route yet')
    adaptive687='use_adaptive_sampling="false"'
    if cy.use_adaptive_sampling:
        require(0<=cy.adaptive_min_samples<=16777216 and 0<=cy.adaptive_threshold<=1,'Adaptive sample controls')
        adaptive687=f'use_adaptive_sampling="true" adaptive_min_samples="{cy.adaptive_min_samples}" adaptive_threshold="{number(cy.adaptive_threshold)}"'
    require(0<=cy.min_light_bounces<=1024 and 0<=cy.max_bounces<=12 and 0<=cy.diffuse_bounces<=1024 and 0<=cy.transmission_bounces<=1024,'Unsupported bounce range')
    require(1<=cy.samples<=256 and not cy.use_sample_subset,'Unsupported sample settings')
    # blender/addon/properties.py and scene/integrator.cpp, in scene-linear units.
    # Only omit the upstream defaults. In particular, indirect=0 disables clamping.
    clamps={}
    for field,default in (('sample_clamp_direct',0.),('sample_clamp_indirect',10.)):
        limit=float(getattr(cy,field))
        require(math.isfinite(limit) and (limit==0 or 1.1754943508222875e-38<=limit<=1.e8),'Invalid '+field)
        if limit!=default:clamps[field]=limit
    clamp_attr=''.join(f' {k}="{number(v)}"' for k,v in clamps.items())
    seed=sampling_seed(scene)
    seed_attr=f' seed="{seed}"' if seed else ''
    w=r.resolution_x*r.resolution_percentage//100;h=r.resolution_y*r.resolution_percentage//100
    require(0<w<=1920 and 0<h<=1080,'Resolution outside supported range')
    # Same sensor-fit rule and binary32 operations as blender_camera_sync.
    f=_F32
    fit=cam.data.sensor_fit
    size=f(cam.data.sensor_height if fit=='VERTICAL' else cam.data.sensor_width)
    xr=f(w)*f(r.pixel_aspect_x)
    yr=f(h)*f(r.pixel_aspect_y)
    require(fit in ('AUTO','HORIZONTAL','VERTICAL') and xr>0 and yr>0 and math.isfinite(xr) and math.isfinite(yr),'Invalid sensor fit or pixel aspect')
    horiz=fit=='HORIZONTAL' or (fit=='AUTO' and xr>yr)
    ratio=xr/yr if horiz else yr/xr
    fov=f(2)*f(math.atan(f(f(.5)*size/f(cam.data.lens))/ratio))
    require(1e-6<=cam.data.clip_start<cam.data.clip_end<=1e7,'Unsupported clip settings')
    # Match blender/sync.cpp, offline integrator settings. This is a final
    # frame, including when Blender was started without a visible window.
    pat=cy.sampling_pattern
    if pat=='BLUE_NOISE':pat='BLUE_NOISE_PURE'
    if pat=='AUTOMATIC' or (pat not in ('TABULATED_SOBOL','BLUE_NOISE_PURE') and
                            not bpy.context.preferences.view.show_developer_ui):
        pat='BLUE_NOISE_PURE'
    require(pat in ('SOBOL_BURLEY','TABULATED_SOBOL','BLUE_NOISE_PURE','BLUE_NOISE_FIRST','BLUE_NOISE_ROUND'),'Unsupported sampling pattern')
    if pat=='TABULATED_SOBOL':
        require(cy.scrambling_distance==1 and not getattr(cy,'auto_scrambling_distance',False),'Unsupported scrambling distance')
    else:
        seed_attr+=f' sampling_pattern="{pat.lower()}"'
    require(0<=cy.light_sampling_threshold<=1,'Unsupported light threshold')
    kind=cy.pixel_filter_type.lower();width=1. if kind=='box' else cy.filter_width
    require(kind in ('box','gaussian','blackman_harris') and .01<=width<=10,'Unsupported film filter')
    require(cy.film_exposure==1.0 and not r.use_multiview,'Unsupported film settings')
    # The Cycles XML reader auto-fits using raster dimensions alone.
    # Carry exact frustum bounds if pixel aspect, shift or sensor fit matters.
    explicit=ortho or cam.data.shift_x!=0 or cam.data.shift_y!=0 or r.pixel_aspect_x!=r.pixel_aspect_y or fit!='AUTO'
    ax,ay=(ratio,f(1)) if horiz else (f(1),ratio)
    ar=ratio
    if ortho:
        scale=f(cam.data.ortho_scale)
        extent=scale/(ar*f(2))
        ax*=extent;ay*=extent
        ar=scale/f(2)
        projection='type="orthograph"'
    else:
        require(.02<=fov<=3.12,'Unsupported FOV')
        projection=f'type="perspective" fov="{number(fov)}"'
    if explicit:
        dx=f(2)*(ar*f(cam.data.shift_x))
        dy=f(2)*(ar*f(cam.data.shift_y))
        plane=[-ax+dx,ax+dx,-ay+dy,ay+dy]
        require(all(abs(v)<=1.e6 for v in plane)and plane[1]-plane[0]>=1.e-6 and plane[3]-plane[2]>=1.e-6,'Invalid viewplane')
        projection+=' '+' '.join(f'viewplane.{k}="{number(v)}"' for k,v in zip(('left','right','bottom','top'),plane))
    raw=resolve(cam).matrix_world.copy()
    # RE_engine_get_camera_model_matrix -> BKE_camera_multiview_model_matrix
    # first calls normalize_m4. Cycles subsequently clears the scale again.
    # Keep both roundings. No view-specific correction or reference inputs.
    require(not r.use_multiview,'Stereo/multiview camera export is not supported')
    raw.normalize()
    basis=raw.copy()
    for j in range(3):
        v=reference_normal(raw.col[j].xyz)
        if j==2:v=tuple(-x for x in v)
        for i in range(3):basis[i][j]=float(v[i])
    require(all(abs(basis.col[i].xyz.dot(basis.col[j].xyz)-float(i==j))<1.e-4 for i in range(3) for j in range(3)),'Non-rigid camera')
    matrix=vec(v for col in basis.col for v in col)
    optics=''
    dof=resolve(cam).data.dof
    if dof.use_dof:
        # Blender uses distance along camera Z including an optional pose bone.
        focus=dof.focus_object
        distance=dof.focus_distance
        if focus:
            target=resolve(focus)
            pose=target.matrix_world.copy()
            bone=target.pose.bones.get(dof.focus_subtarget) if target.pose and dof.focus_subtarget else None
            if bone:pose=pose@bone.matrix
            v=reference_normal(basis.col[2].xyz)
            diff=tuple(f(z) for z in basis.translation-pose.translation)
            distance=abs(v[0]*diff[0]+v[1]*diff[1]+v[2]*diff[2])
        require(dof.aperture_fstop>0,'Invalid f-stop')
        aperture=(f(1) if ortho else f(f(cam.data.lens)*f(.001)))/f(f(2)*f(dof.aperture_fstop))
        count=dof.aperture_blades if dof.aperture_blades>=3 else 0
        require(1.e-10<=aperture<=100 and 1.e-6<=distance<=1.e8 and count<=64 and
                abs(dof.aperture_rotation)<=6.284 and .01<=dof.aperture_ratio<=100,'Invalid lens')
        optics=(f' aperturesize="{number(aperture)}" focaldistance="{number(distance)}"'
                f' blades="{count}" bladesrotation="{number(dof.aperture_rotation)}"'
                f' aperture_ratio="{number(dof.aperture_ratio)}"')
    if scene.world is None:
        ambient='0 0 0'
    elif _node_tree(scene.world) is None:
        ambient=color(scene.world.color)
    else:
        sky=finish(scene.world.node_tree,'OUTPUT_WORLD')
        require(sky.type=='BACKGROUND','Only a constant world is supported')
        strength=input_value(sky,'Strength')
        ambient=color([c*strength for c in input_value(sky,'Color')[:3]])
    limits=''
    for kind352,b in [('diffuse',cy.diffuse_bounces),('transmission',cy.transmission_bounces)]:
        if b<cy.max_bounces or cy.max_bounces>6:
            limits+=f' max_{kind352}_bounce="{b}"'
    lines=['<cycles>',f'<film filter_type="{kind}" filter_width="{number(width)}"/>',
        f'<transform matrix="{matrix}"><camera width="{w}" height="{h}" {projection} nearclip="{number(cam.data.clip_start)}" farclip="{number(cam.data.clip_end)}"{optics}/></transform>',
        f'<integrator max_bounce="{cy.max_bounces}" min_bounce="{cy.min_light_bounces}" light_sampling_threshold="{number(cy.light_sampling_threshold)}" use_light_tree="{str(bool(cy.use_light_tree)).lower()}" use_denoise="false" {adaptive687}{seed_attr}{clamp_attr}{limits}/>',
        f'<background{alpha_attr}><background name="sky" color="{ambient}" strength="1"/><connect from="sky background" to="output surface"/></background>']
    mats={};uv_mats=set();meshes=lights=triangles=0
    placements=mirrors=0
    # Keep real data sharing distinct from numerical equality. RNA pointers
    # are only used as temporary keys and never enter the file.
    users={};sources={};shared=0
    for inst in deps.object_instances:
        ob=inst.object
        if ob.type=='MESH' and not ob.hide_render and inst.show_self:
            key=ob.data.as_pointer()
            users[key]=users.get(key,0)+1
    for inst in deps.object_instances:
        obj=inst.object
        if obj.hide_render or obj.type in {'CAMERA','EMPTY'}:continue
        if inst.is_instance:
            parent=inst.parent
            require(obj.type=='MESH' and parent is not None and parent.type=='EMPTY' and
                    parent.instance_type=='COLLECTION' and parent.instance_collection is not None and
                    inst.particle_system is None,'Only static mesh collection instances')
            require(not parent.hide_render and inst.show_self and not parent.is_holdout and
                    not obj.is_holdout and all(getattr(parent,'visible_'+c)
                    for c in ['camera','diffuse','glossy','transmission','shadow']),
                    'Unsupported visibility on collection instance')
            require(not any(m.show_render!=m.show_viewport for m in obj.modifiers),
                    'Instance modifier differs between viewport and render')
            require(not any(s.type in {'EMPTY','LIGHT','CAMERA'} for s in
                            parent.instance_collection.all_objects),
                    'Nested or non-mesh instance members are unsupported')
            # The evaluated dependency graph includes parent, source and collection offset.
            # Retain the full matrix without decomposing shear or mirrored scales.
            det_instance=inst.matrix_world.to_3x3().determinant()
            require(math.isfinite(det_instance) and abs(det_instance)>1.e-12,
                    'Singular instance transform')
            placements+=1
            mirrors+=int(det_instance<0)
        require(obj.type in {'MESH','LIGHT'},'Unsupported object '+obj.type)
        require(all((obj.type=='LIGHT' and c=='camera') or getattr(obj,'visible_'+c)for c in ['camera','diffuse','glossy','transmission','shadow']),'Ray visibility overrides '+obj.name+' '+str([getattr(obj,'visible_'+c) for c in ['camera','diffuse','glossy','transmission','shadow']]))
        tr=inst.matrix_world.copy()
        if obj.type=='LIGHT':
            light=obj.data
            sun=light.type=='SUN'
            rect=light.type=='AREA'
            require(lights<64 and (sun or rect or (light.type=='POINT' and (light.shadow_soft_size==0 or 1.e-5<=light.shadow_soft_size<=1.e4))),
                    'Expected a full-spread area light, sun or point with a representable radius, maximum 64')
            scale=1.;tint=(1.,1.,1.)
            if light.use_nodes:
                emitter=finish(light.node_tree,'OUTPUT_LIGHT')
                require(emitter.type=='EMISSION','Unsupported light shader')
                tint=input_value(emitter,'Color')[:3];scale=input_value(emitter,'Strength')
            require(light.energy>=0 and light.use_shadow and not light.use_custom_distance,'Unsupported light model')
            require(not light.cycles.is_caustics_light,'Caustic light path not enabled')
            # Match blender/light.cpp and account for the light exposure property.
            gain=f(2.**float(getattr(light,'exposure',0.)))
            strength=[f(f(f(f(c)*f(light.energy))*gain)*f(f(t)*f(scale))) for c,t in zip(light.color,tint)]
            require(all(0<=v<=1.e6 for v in strength),'Light strength out of range')
            # Preserve legacy spelling only when it decodes to the same binary32 values.
            legacy=vec([c*light.energy*t*scale for c,t in zip(light.color,tint)])
            power=legacy if (not sun and [f(float(q)) for q in legacy.split()]==strength) else vec(strength)
            pos=vec(tr.translation)
            normalized=bool(getattr(light,'normalize',True))
            bounces=int(light.cycles.max_bounces)
            require(0<=bounces<=1024,'Light bounce limit out of range')
            if rect:
                require(light.shape in ('SQUARE','RECTANGLE','DISK','ELLIPSE') and not light.cycles.is_portal,
                        'Only planar area lights without portals')
                require(float(light.spread)==float(f(math.pi)),'Area light spread must be 180 degrees')
                u=light.size;v=light.size_y if light.shape in ('RECTANGLE','ELLIPSE') else u
                require(1.e-4<=u<=1.e4 and 1.e-4<=v<=1.e4,'Area light extent outside supported range')
                require(all(abs(sum(tr[k][i]*tr[k][j] for k in range(3))-int(i==j))<=1.e-4
                            for i in range(3) for j in range(3)),
                        'Area lights require orthonormal axes. Apply object scale before export.')
                areaM=vec(v for col in tr.col for v in col)
                mis=str(bool(light.cycles.use_multiple_importance_sampling)).lower()
                norm=str(normalized).lower()
                show=str(bool(obj.visible_camera)).lower()
                ellipse=' ellipse="true"' if light.shape in ('DISK','ELLIPSE') else ''
                lampXML=(f'<transform matrix="{areaM}"><light light_type="area" strength="{power}" size="1" '
                         f'sizeu="{number(u)}" sizev="{number(v)}"{ellipse} use_mis="{mis}" normalize="{norm}" '
                         f'max_bounces="{bounces}" camera_visible="{show}"/></transform>')
            elif sun:
                # Translation has no effect on an infinite light. Preserve the direction
                # of column Z exactly. Non-uniform scale does not affect the sample.
                z=reference_normal(tr.col[2].xyz)
                x=Vector(z).orthogonal().normalized()
                y=Vector(z).cross(x).normalized()
                sunMatrix=vec([*x,0,*y,0,*z,0,0,0,0,1])
                require(0<=light.angle<=math.pi+1.e-6 and (light.angle==0 or light.angle>=1.e-6),
                        'Sun disk outside the supported numerical range')
                angle=number(light.angle)
                mis='true' if light.cycles.use_multiple_importance_sampling else 'false'
                show='true' if obj.visible_camera else 'false'
                norm='true' if normalized else 'false'
                lampXML=(f'<transform matrix="{sunMatrix}"><light light_type="distant" strength="{power}" '
                         f'angle="{angle}" use_mis="{mis}" normalize="{norm}" max_bounces="{bounces}" camera_visible="{show}"/></transform>')
            elif light.shadow_soft_size>0:
                radius=number(light.shadow_soft_size)
                sphere=str(not light.use_soft_falloff).lower()
                mis=str(bool(light.cycles.use_multiple_importance_sampling)).lower()
                norm=str(normalized).lower()
                visible=str(bool(obj.visible_camera)).lower()
                lampXML=(f'<transform translate="{pos}"><light light_type="point" strength="{power}" size="{radius}" '
                         f'is_sphere="{sphere}" use_mis="{mis}" normalize="{norm}" max_bounces="{bounces}" camera_visible="{visible}"/></transform>')
            else:
                # Leave existing zero-radius light inputs byte identical when possible.
                extra='' if normalized and bounces>=cy.max_bounces else f' normalize="{str(normalized).lower()}" max_bounces="{bounces}"'
                lampXML=f'<transform translate="{pos}"><light light_type="point" strength="{power}" size="0" use_mis="false"{extra}/></transform>' 
            lamp='lamp'+str(lights) if lights else 'lamp'
            lines.extend([f'<shader name="{lamp}"><emission name="em" color="1 1 1" strength="1"/><connect from="em emission" to="output surface"/></shader>',
            f'<state shader="{lamp}">{lampXML}</state>'])
            lights+=1;continue
        meshKey=obj.data.as_pointer()
        multi=users.get(meshKey,0)>1
        mesh=obj.to_mesh()
        try:
            mesh.calc_loop_triangles()
            faces={};corner_ids={}
            det=tr.to_3x3().determinant()
            # RNA normals_domain assumes the renderer cannot handle sharp faces.
            # Cycles supports them and asks for normals_domain(true) instead.
            attr=mesh.attributes.get('custom_normal')
            if attr is not None and attr.domain in ('POINT','FACE','CORNER'):
                domain=attr.domain
            else:
                edge=mesh.attributes.get('sharp_edge')
                if edge is None:domain='POINT'
                else:
                    sharp=[e.value for e in edge.data]
                    domain='FACE' if all(sharp) else 'CORNER' if any(sharp) else 'POINT'
            corner=domain=='CORNER' 
            loops=mesh.corner_normals if corner else None
            for tri in mesh.loop_triangles:
                smooth=tri.use_smooth and domain!='FACE'
                group=faces.setdefault((tri.material_index,smooth),[])
                corner_ids.setdefault((tri.material_index,smooth),[]).extend(tri.loops)
                if smooth:
                    # Cycles XML stores one normal per vertex. Duplicate positions only
                    # where adjacent corners have a genuinely different normal.
                    require(abs(det)>1.e-12,'Singular normal transform')
                    for vi,li in zip(tri.vertices,tri.loops):
                        normal=loops[li].vector if corner else mesh.vertices[vi].normal
                        require(.998<normal.length_squared<1.002,'Invalid smooth normal')
                        group.append((vi,tuple(normal)))
                else:
                    a,b,c=tri.vertices
                    group.extend((a,b,c))
            for (slot,smooth),indices in faces.items():
                slots=obj.material_slots
                require((slot==0 and not len(slots)) or 0<=slot<len(slots),
                        'Material index outside evaluated mesh slots')
                m=slots[slot].material if len(slots) else None
                if m not in mats:
                    key='surf'+str(len(mats))
                    shader=material(m,key)
                    if '<texture_coordinate ' in shader:uv_mats.add(m)
                    lines.append(shader);mats[m]=key
                uv_attr=''
                if m in uv_mats:
                    # Keep one value per triangle corner, independent of split normals,
                    # shared vertices, negative UVs, non-default active edit layers and seams.
                    layers=[q for q in mesh.uv_layers if q.active_render]
                    require(len(layers)==1,'Missing active render UV map')
                    src=layers[0].uv
                    require(len(src)==len(mesh.loops),'Incomplete active render UV map')
                    loops530=corner_ids[slot,smooth]
                    require(len(loops530)==len(indices),'Corner alignment failure')
                    xyz=[tuple(src[i].vector)for i in loops530]
                    require(all(len(v)==2 and all(-65536.<=e<=65536. for e in v)for v in xyz),'Invalid UV values')
                    uv_attr=' UV="'+' '.join(vec(v)for v in xyz)+'"' 
                lookup={v:j for j,v in enumerate(dict.fromkeys(indices))}
                count=len(indices)//3;triangles+=count
                ids=' '.join(str(lookup[j])for j in indices);sizes=' '.join(['3']*count)
                if smooth:
                    points=' '.join(vec(mesh.vertices[v].co) for v,n in lookup)
                    normals=' '.join(vec(n) for v,n in lookup)
                    matrix=vec(v for col in tr.col for v in col)
                    lines.append(f'<state shader="{mats[m]}" interpolation="smooth"><transform matrix="{matrix}"><mesh P="{points}" N="{normals}" nverts="{sizes}" verts="{ids}"{uv_attr}/></transform></state>')
                elif det<0 or multi:
                    # Reversing winding after baking mirrors changes the order of the
                    # barycentric sum. Leave it to Cycles' negative-scale flag instead.
                    require(abs(det)>1.e-12,'Singular mesh transform')
                    points=' '.join(vec(mesh.vertices[j].co) for j in lookup)
                    matrix=vec(v for col in tr.col for v in col)
                    lines.append(f'<state shader="{mats[m]}" interpolation="flat"><transform matrix="{matrix}"><mesh P="{points}" nverts="{sizes}" verts="{ids}"{uv_attr}/></transform></state>')
                else:
                    points=' '.join(vec(bake(tr,mesh.vertices[j].co))for j in lookup)
                    lines.append(f'<state shader="{mats[m]}"><mesh P="{points}" nverts="{sizes}" verts="{ids}"{uv_attr}/></state>')
                if multi:
                    # The same evaluated mesh, material slot, interpolation,
                    # topology and coordinates are all required. Matrix values
                    # belong to the object and intentionally differ.
                    geometry=lines[-1].split('<mesh ',1)[1]
                    key=(meshKey,slot,mats[m],smooth,geometry)
                    if key in sources:
                        lines[-1]=lines[-1].replace('<state ',f'<state mesh_ref="{sources[key]}" ',1)
                        shared+=1
                    else:
                        sources[key]=meshes
                meshes+=1
        finally:obj.to_mesh_clear()
    require(0<triangles<=150000 and meshes<=512 and len(mats)+lights<=128,'Geometry or shader limits')
    if any('<principled_bsdf ' in l for l in lines):
        require(0<=cy.glossy_bounces<=1024 and cy.caustics_reflective and cy.caustics_refractive,'Unsupported caustics or glossy bounce settings')
        require(0<=cy.blur_glossy<=10,'Glossy blur out of range')
        extra=f' max_glossy_bounce="{cy.glossy_bounces}" filter_glossy="{number(cy.blur_glossy)}"'
        lines[3]=lines[3][:-2]+extra+'/>'
    lines.append('</cycles>')
    raw=('\n'.join(lines)+'\n').encode('ascii')
    packet=struct.pack('<8s6I',b'CY51XML1',w,h,cy.samples,len(raw),0,0)+raw
    packet+=b'\0'*((-len(packet))%16)
    require(256<=len(packet)<=4194304,'File size unsupported')
    info=dict(width=w,height=h,spp=cy.samples,sha=hashlib.sha256(packet).hexdigest(),triangles=triangles,meshes=meshes,lights=lights,materials=len(mats),expandedInstances=placements,linkedMeshes=shared,mirroredInstances=mirrors,words=len(packet)//4,projection=cam.data.type,fov=None if ortho else float(fov),viewplane=list(map(float,plane)) if explicit else None,filter=kind,widthFilter=float(width),space='world')
    if clamps:info['limits']=clamps
    if r.film_transparent:info['transparent']=True
    if cy.use_animated_seed or seed:
        info['sampling']=dict(seed=seed,base=cy.seed,animated=bool(cy.use_animated_seed),
                              frame=scene.frame_current,subframe=scene.frame_subframe)
    return packet,info

def export_evaluated(depsgraph):
    """Capture the current Cycles evaluation as (bytes, metadata) with no file writes.
    The caller retains ownership of the Blender dependency graph. No RNA pointer
    escapes this call. Use this before dispatching work to a background thread.
    """
    require(depsgraph is not None and depsgraph.mode in ('RENDER','VIEWPORT'),'Invalid dependency graph')
    return _encode(depsgraph.scene_eval,depsgraph)

def export(scene,out):
    deps=bpy.context.evaluated_depsgraph_get()
    require(scene.original.as_pointer()==deps.scene_eval.original.as_pointer(),'Wrong scene for active graph')
    packet,info=_encode(scene,deps)
    size=struct.unpack_from('<I',packet,20)[0]
    out=Path(out)
    out.with_suffix('.xml').write_bytes(packet[32:32+size])
    out.with_suffix('.kg').write_bytes(packet)
    out.with_suffix('.json').write_text(json.dumps(info,indent=2))
    return info
