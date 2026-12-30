# SPDX-License-Identifier: Apache-2.0
"""In-process shaderc + SPIRV-Tools build. No shell, glslc, spirv-as or subprocess."""
import ctypes as c,os,struct,hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
import argparse
cli=argparse.ArgumentParser(description='Rebuild the fourteen unique SPIR-V modules for the tested Cycles runtime and check the generated Vulkan header')
cli.add_argument('library',type=Path,help='Folder with shaderc.dll and SPIRV-Tools-shared.dll')
cli.add_argument('output',type=Path,help='Separate empty output directory')
cli.add_argument('--shader',type=Path,default=Path(__file__).with_name('stages.comp'))
args=cli.parse_args()
if not __debug__:raise RuntimeError('Assertions required')
lib=args.library.resolve()
d=args.output.resolve();d.mkdir(parents=True,exist_ok=True)
assert not any(d.iterdir()),'use an empty build directory'

search=os.add_dll_directory(str(lib))
cc=c.CDLL(str(lib/'shaderc.dll'));sp=c.CDLL(str(lib/'SPIRV-Tools-shared.dll'))
P=c.c_void_p;Z=c.c_size_t;I=c.c_int;S=c.c_char_p
class B(c.Structure):_fields_=[('data',P),('n',Z)]
def api(lib,name,T,*args):
    f=getattr(lib,name)
    f.restype=T;f.argtypes=list(args)
    return f
compiler=api(cc,'shaderc_compiler_initialize',P)()
options=api(cc,'shaderc_compile_options_initialize',P)()
ctx=api(sp,'spvContextCreate',P,I)(18)
assert compiler and options and ctx
api(cc,'shaderc_compile_options_set_target_env',None,P,I,I)(options,0,(1<<22)|(1<<12))
api(cc,'shaderc_compile_options_set_optimization_level',None,P,I)(options,2)
make=api(cc,'shaderc_compile_into_spv',P,P,S,Z,I,S,S,P)
validate=api(sp,'spvValidateBinary',I,P,P,Z,P)
def audit(raw):
    assert len(raw)%4==0 and raw[:4]==b'\x03\x02\x23\x07'
    assert validate(ctx,raw,len(raw)//4,None)==0

def reshape(body):
    """Preserve roundoff, sampling order, invalid nodes and the original light PDF."""
    def single(a,b):
        nonlocal body
        assert body.count(a)==1,a
        body=body.replace(a,b)
    single('U kind430=bits(kg(a,l));','U kind430=bits(kg(a,l));\n        V axis570,dir570;float cos570,angle570,lo570,hi570;')
    single('return importance(a.transmission,n,c,scale(c,-1.f),ca,kg(a,j),kg(a,j+1),kg(a,j+2),1.f,ratio(1.f,ca));',
           'axis570=c;dir570=scale(c,-1.f);cos570=ca;angle570=kg(a,j);lo570=1.f;hi570=ratio(1.f,ca);')
    single('        if(kind430==0u){','        else if(kind430==0u){')
    single('return importance(a.transmission,n,safe(scale(to,-1.f)),dir430,cap,0.f,kg(a,j+1),kg(a,j+2),lo,hi);',
           'axis570=safe(scale(to,-1.f));dir570=dir430;cos570=cap;angle570=0.f;lo570=lo;hi570=hi;')
    single('        if(kind430!=3u)return none;','        else {\n        if(kind430!=3u)return none;')
    single('return importance(a.transmission,n,axis,d,cu,kg(a,j),kg(a,j+1),kg(a,j+2),kg_distance,farD);',
           '''axis570=axis;dir570=d;cos570=cu;angle570=kg(a,j);lo570=kg_distance;hi570=farD;
        }
        return importance(a.transmission,n,axis570,dir570,cos570,angle570,kg(a,j+1),kg(a,j+2),lo570,hi570);''')
    # Keep the single-emitter exit before any accumulation or any change to pdf.
    single('''    if(count==1){
        if(target430>=0&&target430!=first)return -1;
        Pair only430=emitter430(a,first,p,n);
        if(!(only430.hi>0.f))return -1;
        return ~idx(a,36,first*8+3);
    }''','    if(count==1&&target430>=0&&target430!=first)return -1;')
    single('        Pair v=emitter430(a,ix,p,n);','''        Pair v=emitter430(a,ix,p,n);
        if(count==1){
            if(!(v.hi>0.f))return -1;
            return ~idx(a,36,first*8+3);
        }''')
    for right in ('h','r'):
        single('Pair x=nodeWeight(a,l,p,n),y=nodeWeight(a,'+right+',p,n);','''Pair x=Pair(0.f,0.f),y=x;
        for(int child570=0;child570<2;child570++){
            Pair value570=nodeWeight(a,child570==0?l:'''+right+''',p,n);
            if(child570==0)x=value570;else y=value570;
        }
        ''')
    return body

def compile_stage(path,i,matte,tree):
    import re
    body=path.read_text()
    if i in (2,6) and (not matte or tree):body=reshape(body)
    # Constant-fold dispatch before inlining. The stage index is a build constant.
    body=body.replace('void dispatchOne(int stage,int id){','void dispatchOne(int id){').replace('dispatchOne(KG_STAGE,int(id))','dispatchOne(int(id))')
    body=re.sub(r'\bstage\b','KG_STAGE',body)
    if i in [2,6,8]:
        assert body.count('if(mattePath&&KG_STAGE==2){')==1
        if i!=2 or not matte:
            body=body.replace('if(mattePath&&KG_STAGE==2){','if(KG_STAGE==9){')
        if i==2 and matte:
            assert body.count('if(KG_STAGE==2){')==1
            body=body.replace('if(KG_STAGE==2){','if(KG_STAGE==9){')
        if matte:
            assert body.count('bool mattePath=bits(kg(a,58))==0x4c414d42u;')==1
            body=body.replace('bool mattePath=bits(kg(a,58))==0x4c414d42u;','bool mattePath=true;')
            if tree is not None:
                assert body.count('bits(kg(a,518))!=0u')==3
                body=body.replace('bits(kg(a,518))!=0u',('true' if tree else 'false'))
            if i in (6,8):
                key='if(KG_STAGE=='+str(i)+'){'
                assert body.count(key)==2
                before,after=body.rsplit(key,1)
                body=before+'if(KG_STAGE==9){'+after
        else:
            body=body.replace('if(mattePath&&KG_STAGE!=7){','if(KG_STAGE==9){')
    guard='if(KG_STAGE=='
    j=0
    while True:
        mark=body.find(guard,j)
        if mark==-1:break
        start=mark+len(guard);idx=int(body[start])
        assert body[start+1:start+3]=='){'
        top=start+2;depth=1;z=top
        while depth:
            z+=1
            depth+=int(body[z]=='{')-int(body[z]=='}')
        if idx!=i:body=body[:mark]+body[z+1:];j=mark
        else:j=mark+len(guard)
    if i==0:
        a=body.index('    int depth=QSTATE.depth;')
        b=body.index('    finish(-20);',a)
        body=body[:a]+body[b:]
    h,t=body.split('\n',1)
    assert h.startswith('#version')
    code=(h+'\n#define KG_STAGE '+str(i)+'\n'+t).encode()
    res=make(compiler,code,len(code),2,path.name.encode(),b'main',options)
    assert res
    try:
        if api(cc,'shaderc_result_get_compilation_status',I,P)(res)!=0:
            raise RuntimeError(api(cc,'shaderc_result_get_error_message',S,P)(res).decode()[:580])
        n=api(cc,'shaderc_result_get_length',Z,P)(res)
        raw=c.string_at(api(cc,'shaderc_result_get_bytes',P,P)(res),n)
    finally:api(cc,'shaderc_result_release',None,P)(res)
    audit(raw)
    txt=c.POINTER(B)()
    assert api(sp,'spvBinaryToText',I,P,P,Z,I,P,P)(ctx,raw,len(raw)//4,8,c.byref(txt),None)==0
    try:
        text=c.string_at(txt.contents.data,txt.contents.n).decode()
    finally:api(sp,'spvTextDestroy',None,P)(txt)
    rows=text.splitlines()
    out=[];annotations=[];n=0
    for line in rows:
        if ' Fma ' in line:
            k,eq,op,t,gl,cmd,x,y,z=line.split()
            assert op=='OpExtInst' and cmd=='Fma'
            out += [f'%mul{n} = OpFMul {t} {x} {y}',f'{k} = OpFAdd {t} %mul{n} {z}']
            annotations.extend([f'OpDecorate %mul{n} NoContraction',f'OpDecorate {k} NoContraction'])
            n+=1
            continue
        if re.search(' = OpF(Mul|Add|Sub|Div|Rem|Mod|Negate) ',line):
            annotations.append('OpDecorate '+line.split()[0]+' NoContraction')
        out.append(line)
    i=next(i for i,line in enumerate(out)if 'OpDecorate 'in line)
    seen={line.strip() for line in out if 'NoContraction' in line}
    out[i:i]=[a for a in dict.fromkeys(annotations) if a not in seen]
    assembly=('\n'.join(out)+'\n').encode()
    binary=c.POINTER(B)()
    assert api(sp,'spvTextToBinary',I,P,S,Z,P,P)(ctx,assembly,len(assembly),c.byref(binary),None)==0
    try:final=c.string_at(binary.contents.data,binary.contents.n*4)
    finally:api(sp,'spvBinaryDestroy',None,P)(binary)
    audit(final)
    return final,dict(bytes=len(final),sha=hashlib.sha256(final).hexdigest(),pre=hashlib.sha256(raw).hexdigest(),split=n,decorations=len(annotations))

sha=lambda b:hashlib.sha256(b).hexdigest()
hdr='#pragma once\n#include <cstdint>\nstruct KernelCode {const uint32_t*words;size_t bytes;unsigned slot;const char *sha;};\n'
known={};table=[];manifest={};
built={}
def save(f,b):
    f.parent.mkdir(parents=True,exist_ok=True)
    if not f.exists():f.write_bytes(b)
    assert f.read_bytes()==b
for profile in ('older','flat','tree'):
    code=[];manifest[profile]=[]
    for j in range(9):
        rel=f'bin/orb238_{j}exact/scene.spv'
        key=(j,profile if j in (2,6) else ('older' if profile=='older' else 'both') if j==8 else 'all')
        if key not in built:
            built[key]=compile_stage(args.shader,j,profile!='older',profile=='tree' if j!=8 else None)
        raw,r=built[key]
        h=sha(raw);assert h==r['sha'] and len(raw)==r['bytes'] and raw[:4]==b'\x03\x02\x23\x07'
        save(d/profile/rel,raw)
        if h not in known:
            slot=len(known);sym='stage572_'+str(slot)
            hdr+='static const uint32_t '+sym+'[]={\n'
            hdr+=''.join(','.join(hex(v)for v in struct.unpack('<'+'I'*(len(raw[i:i+64])//4),raw[i:i+64]))+',\n'for i in range(0,len(raw),64))+'};\n'
            known[h]=(slot,sym)
        slot,sym=known[h]
        code.append('{'+sym+',sizeof('+sym+'),'+str(slot)+',"'+h+'"}')
        manifest[profile].append(dict(r,slot=slot))
    table.append('{'+','.join(code)+'}')
    live=[i for i in range(9)if profile=='older'or i not in (4,5)]
    print(profile,[(j,manifest[profile][j]['bytes'])for j in [2,6,8]],sum(manifest[profile][j]['bytes']for j in live))
assert len(known)==14
save(d/'kernels.h',(hdr+'static const KernelCode codeSets[][9]={'+','.join(table)+'};\n').encode())
save(d/'spirv.json',json.dumps(manifest,indent=2).encode())
print('source',sha((d/'kernels.h').read_bytes()),'manifest',sha((d/'spirv.json').read_bytes()))

assert sha((d/'kernels.h').read_bytes())=='e2ec4b707f694273d8b399019719fdaa155ab3885eeb93658da86a251c8f242a'
assert sha((d/'spirv.json').read_bytes())=='a6946dc5ee415940998b701c3e7ac4f854521feb8917d425eb168c5b4c23888d'
