# SPDX-License-Identifier: GPL-3.0-or-later
import sys,re,subprocess as sp,concurrent.futures as cf,tarfile
from pathlib import Path
home=Path(__file__).resolve().parent
root=home/'blender'
gen=home/'rna'
gen.mkdir(exist_ok=True)
src=root/'source/blender'
dna=src/'makesdna/intern'
rna=src/'makesrna/intern'
def group(where,name):
 data=(where/'CMakeLists.txt').read_text(encoding='utf8')
 lines=data.split('set('+name+'\n',1)[1].split('\n)',1)[0].splitlines()
 return [x.strip() for x in lines if x.strip() and not x.strip().startswith('#')]
headers=[(src/'makesdna'/Path(x).name).resolve() for x in group(src,'SRC_DNA_INC')]
assert all(f.is_file() for f in headers)
(gen/'dna_includes_all.h').write_text(''.join('#include "'+x.as_posix()+'"\n' for x in headers))
(gen/'dna_includes_as_strings.h').write_text(''.join('"'+x.name+'",\n' for x in headers))
dirs=[gen,root/'intern/atomic',root/'intern/atomic/intern',root/'intern/guardedalloc',root/'extern',src/'makesdna',dna,src/'python']
dirs+=[(rna/x).resolve() for x in group(rna,'INC') if '$' not in x]
flags=['-target','x86_64-windows-gnu','-DNDEBUG','-DWITH_DNA_GHASH','-DFMT_HEADER_ONLY','-DWITH_CYCLES','-DWITH_PYTHON','-D_USE_MATH_DEFINES','-DWIN32_LEAN_AND_MEAN','-DNOMINMAX','-ffunction-sections','-fdata-sections','-O0','-g0','-w']+['-I'+str(d) for d in dirs]
zig=sys.argv[1]
def run(args,log):
 with (gen/log).open('wb')as file:
    rc=sp.run(args,stdout=file,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW|sp.BELOW_NORMAL_PRIORITY_CLASS).returncode
 if rc:
    lines=(gen/log).read_text(errors='replace').splitlines()
    print(log,next((line for line in lines if 'error:' in line or 'undefined' in line),str(lines[:3])),flush=True)
 return rc==0
def obj(f):return gen/(f.name+'.o')
def compile(f):
 if obj(f).exists():return True
 return run([zig,*(['cc','-std=gnu11'] if f.suffix=='.c' else ['c++','-std=c++20']),*flags,*(['-include','windows.h','-include','sys/time.h','-include','unistd.h','-include','versionhelpers.h'] if f.name=='clog.c' else []),'-Wno-c++11-narrowing','-c',f,'-o',obj(f)],f.name+'.log')
def link(name,files):
 exe=gen/(name+'.exe')
 with cf.ThreadPoolExecutor(max_workers=5) as pool:
    res=list(pool.map(compile,files))
 print(name,sum(res),len(res),flush=True)
 if not all(res):sys.exit(1)
 if not run([zig,'c++','-target','x86_64-windows-gnu','-Wl,--gc-sections','-s',*map(obj,files),'-o',exe],name+'.log'):sys.exit(1)
 return exe
shared=[(dna/x).resolve() for x in group(dna,'BLENLIB_SRC') if not x.endswith(('gsqueue.cc','threads.cc','time.cc'))]+list((root/'intern/guardedalloc/intern').glob('*.cc'))+[dna/'dna_utils.cc']
if not (gen/'dna_type_offsets.h').exists():
 maker=link('makesdna',shared+[dna/'makesdna.cc'])
 if not run([maker,gen/'dna.cc',gen/'dna_type_offsets.h',gen/'dna_verify.cc',gen/'dna_struct_ids.cc',(src/'makesdna').as_posix()+'/'],'generate-dna.log'):sys.exit(1)
 print('dna done',flush=True)
files=[dna/'dna_defaults.c',dna/'dna_genfile.cc',gen/'dna.cc',gen/'dna_struct_ids.cc',gen/'dna_verify.cc']
files+=[(rna/x).resolve() for x in group(rna,'DEFSRC')+group(rna,'APISRC')+group(rna,'SRC') if x.endswith(('.cc','.c'))]
assert all(f.is_file() for f in files),[f.name for f in files if not f.is_file()]
maker=link('makesrna',shared+files)
if not run([maker,gen.as_posix()+'/',gen.as_posix()+'/'],'generate-rna.log'):sys.exit(1)
print('rna generated', (gen/'RNA_blender_cpp.hh').stat().st_size)





