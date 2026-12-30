# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolate OHOS changes to a 4.5.16 tree. Record three-way conflicts before selection."""
import hashlib,json,tarfile,os,sys,subprocess as sp,shutil,concurrent.futures as cf
from pathlib import Path,PurePosixPath
here=Path(__file__).resolve().parent
source=here/'blender'
home=here
cache=here/'cache'
def sha(b):return hashlib.sha256(b).hexdigest()
inputs=[cache/'blender-4.5.12.tar.xz',home/'upstream-ohos.tar.gz',cache/'blender-4.5.16.tar.xz']
def index(which):
    path=inputs[which]
    out={}
    with tarfile.open(path,'r|*') as tf:
        for i in tf:
            if not i.isfile(): continue
            key=i.name.split('/',1)[-1]
            if not key.startswith(('source/','extern/','intern/','release/','scripts/','build_files/')) and key not in ('CMakeLists.txt','COPYING'):continue
            assert '..' not in PurePosixPath(key).parts and not PurePosixPath(key).is_absolute()
            if key.startswith(('scripts/presets/','release/datafiles/fonts/')) and which!=2:continue
            b=tf.extractfile(i).read()
            out[key]=sha(b)
            if which==2:
                p=source/key
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_bytes(b)
    print('files',which,len(out),flush=True)
    return out
def gather(path,want):
    bag={}
    with tarfile.open(path,'r|*')as tf:
        for i in tf:
            k=i.name.split('/',1)[-1]
            if i.isfile() and k in want:bag[k]=tf.extractfile(i).read()
    return bag
if __name__=='__main__':
    assert not source.exists()
    source.mkdir()
    with cf.ThreadPoolExecutor(3)as pool: a,b,c=pool.map(index,range(3))
    want={k for k in b if a.get(k)!=b[k]}
    diff={k for k in want if c.get(k)!=a.get(k) and c.get(k)!=b[k]}
    print('fork changes',len(want),'overlap',len(diff),flush=True)
    records={k:dict(base=a.get(k),port=b.get(k),upstream=c.get(k)) for k in sorted(want)}
    (here/'changes.json').write_text(json.dumps(records,indent=1),'utf8')
    with cf.ThreadPoolExecutor(2)as pool:
        ao=pool.submit(gather,inputs[0],diff).result() if diff else {}
        bo=pool.submit(gather,inputs[1],want).result()
    failed=[]
    for k in sorted(want):
        path=source/k
        if k in diff:
            d=here/'overlap'/k
            d.mkdir(exist_ok=True,parents=True)
            for name,data in [('base',ao.get(k,b'')),('ohos',bo[k]),('stock',path.read_bytes() if path.is_file() else b'')]:
                (d/name).write_bytes(data)
            r=sp.run(['git','merge-file','-p','stock','base','ohos'],cwd=d,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=sp.CREATE_NO_WINDOW)
            (d/'merged').write_bytes(r.stdout)
            if r.returncode:
                failed.append(k)
                continue
            data=r.stdout
        else:data=bo[k]
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(data)
    print('merge conflicts',failed[:18],flush=True)
    (here/'stage.json').write_text(json.dumps(dict(archives={p.name:sha(p.read_bytes())for p in inputs},port_count=len(want),conflicts=failed,overlap=sorted(diff)),indent=2),'utf8')

