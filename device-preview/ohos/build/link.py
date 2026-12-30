# SPDX-License-Identifier: GPL-3.0-or-later
import sys,runpy,subprocess as sp,json,hashlib
from pathlib import Path
base=Path(__file__).resolve().parent
import os
d=runpy.run_path(str(base/'compile.py'))
globals().update({k:v for k,v in d.items() if not k.startswith('__')})
host=Path(os.environ['MC_HOST_LIB'])
files=core+bindings
with cf.ThreadPoolExecutor(5) as pool:
    ok=list(pool.map(compile_one,files))
print('compiled',sum(ok),len(files),flush=True)
if not all(ok):sys.exit(1)
libs=[host/'libblender.so',host/'libpython3.11.so.1.0']
libs+=[host/('libcx'+name+'.so')for name in 'OpenImageIO OpenImageIO_Util OpenColorIO tbb pugixml zstd fmt Imath-3_2 jpeg z OpenEXR'.split()]
assert all(p.exists()for p in libs)
cmd=[tool/'clang++.exe',*target,'-shared','-Wl,-z,defs,--gc-sections,--error-limit=0,-soname,lib_cycles.so','-Wl,-Bsymbolic-functions',*[obj(f)for f in files],'-L'+str(host),*['-l:'+p.name for p in libs],'-lvulkan','-ldl','-lm','-o',base/'lib_cycles.so']
if not run(cmd,base/'link.log'):
    print('link failure count',sum('undefined symbol:' in line for line in (base/'link.log').read_text('utf8','replace').splitlines()))
    sys.exit(1)
elf=base/'lib_cycles.so'
dynamic=sp.check_output([tool/'llvm-readelf.exe','-d',elf],creationflags=sp.CREATE_NO_WINDOW).decode()
needed=re.findall(r'Shared library: \[(.*?)\]',dynamic)
assert 'libblender.so' in needed and all('/' not in p and chr(92) not in p and ':' not in p for p in needed)
assert all((host/p).is_file() or p in ('libc.so','libvulkan.so','libdl.so','libm.so') for p in needed)
raw=elf.read_bytes()
assert b'PyInit__cycles' in raw and b'maleoon_render' in raw and b'mc_trace' in raw
assert all(str(p).encode() not in raw for p in (base,sdk,prefix,host))
(base/'module.json').write_text(json.dumps(dict(sha256=hashlib.sha256(raw).hexdigest(),needed=needed,objects=len(files),device='MALEOON',linked=True,loaded=False),indent=2),'utf8')
print('linked',elf.stat().st_size,'dependencies',len(needed),flush=True)

