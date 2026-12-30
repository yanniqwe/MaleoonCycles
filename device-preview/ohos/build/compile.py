# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross compile upstream 4.5.16 Cycles against the actual app header configuration."""
from pathlib import Path
import json,re,os,sys,hashlib,subprocess as sp,ast,concurrent.futures as cf,time
base=Path(__file__).resolve().parent
root=base/'blender'
src=root/'intern/cycles'
bl=root/'source/blender'
import os
sdk=Path(os.environ['MC_NDK'])
prefix=Path(os.environ['MC_PREFIX'])
diag=base/'obj'
diag.mkdir(exist_ok=True)
tool=sdk/'llvm/bin'
rna=base/'rna'
target=['--target=aarch64-linux-ohos','--sysroot='+str(sdk/'sysroot')]
def run(cmd,file):
    with file.open('wb')as stream:
        r=sp.run(cmd,stdout=stream,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW|sp.BELOW_NORMAL_PRIORITY_CLASS)
    if r.returncode:
        s=file.read_text('utf8','replace').splitlines()
        print(file.stem, next((line.split('error:')[-1][:130]for line in s if 'error:' in line),str(s[-1:])[:130]),flush=True)
    return r.returncode==0
def config():
    data=ast.literal_eval(ast.parse((base/'sysconf.py.txt').read_text('utf8')).body[0].value)
    assert data['SIZEOF_VOID_P']==8 and data['MULTIARCH']=='aarch64-linux-ohos' and not data['Py_DEBUG']
    lines=['#pragma once','#define _GNU_SOURCE 1']
    py=base/'cache/Python-3.11.11'
    tmpl=(py/'pyconfig.h.in').read_text('utf8')
    for k in re.findall(r'^#undef\s+(\w+)',tmpl,re.M):
        v=data.get(k)
        if k in ('_GNU_SOURCE','HAVE_GCC_ASM_FOR_X87','HAVE_GCC_ASM_FOR_MC68881'): continue
        if isinstance(v,int) and (v!=0 or k.startswith('SIZEOF_')):lines.append('#define '+k+' '+str(v))
        if k=='PLATFORM':lines.append('#define PLATFORM "linux"')
    (diag/'pyconfig.h').write_text('\n'.join(lines)+'\n','utf8')
folders="device/maleoon device integrator session device/cpu device/dummy device/multi kernel/device/cpu bvh scene graph subd util".split()
core=[p for d in folders for p in sorted((src/d).glob("*.cpp")) if p.stem not in {"windows","hiprt","embree","optix"}]
core+=list((root/'intern/sky/source').glob('*.cpp'))
bindings=sorted((src/'blender').glob('*.cpp'))
inc=[diag,src,rna,rna/'intern',base/'cache/Python-3.11.11/Include',prefix/'include',root/'intern/sky/include',root/'intern/mikktspace',root/'intern/atomic',root/'intern/atomic/intern',root/'intern/guardedalloc',root/'intern/clog',root/'extern',root/'extern/libc_compat',root/'extern/fast_float',bl/'python/intern',bl/'python',src/'blender']
inc+=[bl/name for name in ('blenlib blenkernel makesrna makesdna render depsgraph imbuf gpu gpu/intern geometry nodes windowmanager blentranslation draw blenfont animrig editors/include blenloader compositor bmesh io/common sequencer modifiers asset_system functions simulation blenloader/intern').split()]
common=[tool/'clang++.exe',*target,'-std=c++20','-O1','-DNDEBUG','-ffp-contract=off','-fno-fast-math','-fPIC','-fvisibility=hidden','-fvisibility-inlines-hidden','-fexceptions','-ffunction-sections','-fdata-sections','-include','arm_neon.h','-DWITH_OCIO','-DWITH_SYSTEM_PUGIXML','-DWITH_PUGIXML','-DCCL_NAMESPACE_BEGIN=namespace ccl {','-DCCL_NAMESPACE_END=}','-DCCL_NAMESPACE=::ccl','-DWITH_CYCLES','-DWITH_PYTHON','-D__OHOS__','-Wno-deprecated-declarations',*[f'-I{x}' for x in inc],*[f'-ffile-prefix-map={x}={k}' for k,x in enumerate([base,prefix,sdk])]]
def obj(f):return diag/('_'.join(f.relative_to(root).parts)+'.o')
def compile_one(f):
    p=obj(f)
    extra=[]
    if f==src/'scene/mesh.cpp':extra=['-include',diag/'mesh_compat.h']
    cmd=[*common,*extra,'-c',f,'-o',p]
    key=hashlib.sha256(f.read_bytes()+str(cmd).encode()).hexdigest()
    stamp=p.with_suffix('.hash')
    if p.exists() and stamp.exists() and stamp.read_text()==key:return True
    ok=run(cmd,p.with_suffix('.log'))
    if ok:stamp.write_text(key)
    return ok
if __name__=='__main__':
    (diag/'mesh_compat.h').write_text('typedef unsigned int uint;\n')
    mode=sys.argv[1]
    if mode!='core':config()
    files={'core':core,'bindings':bindings,'both':bindings+core,'entry':[bl/'python/intern'/f for f in ('bpy_interface.cc','bpy_app_build_options.cc')]}[mode]
    with cf.ThreadPoolExecutor(6 if mode=='core' else 4) as pool:
        ok=list(pool.map(compile_one,files))
    print(mode,sum(ok),len(files),flush=True)
    if not all(ok):sys.exit(1)

