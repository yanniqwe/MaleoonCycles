# SPDX-License-Identifier: GPL-3.0-or-later
"""Final-frame only. The production transport never spawns a worker."""
import hashlib
import json
import math
import struct
import sys
import time

MODES = {"MALEOON": 34}
def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def selected(graph):
    return graph.scene_eval.cycles.device != "CPU"

def validate_input(packet, info):
    require(isinstance(packet, bytes) and 256 <= len(packet) <= 4*1024**2, "Invalid scene data")
    tag,w,h,n,count,r0,r1=struct.unpack_from("<8s6I",packet)
    require(tag==b'CY51XML1' and not (r0 or r1) and 0<count<=len(packet)-32 and
            len(packet)==((32+count+15)&~15) and not any(packet[32+count:]), "Invalid scene header")
    require((w,h,n)==(info["width"],info["height"],info["spp"]) and
            0<w<=1920 and 0<h<=1080 and 0<n<=256, "Invalid frame dimensions")
    require(info["sha"]==hashlib.sha256(packet).hexdigest(), "Stale scene")
    return w,h,n

def validate_film(raw, mode, w, h, spp, transparent):
    require(mode==34 and isinstance(raw,bytes) and len(raw)==4*(2080+4*w*h), "Invalid output extent")
    head=struct.unpack_from('<15f',raw)
    require(all(math.isfinite(x) and x>=0 and x.is_integer() for x in head),"Invalid device counters")
    require(head[:5]==(51,mode,0,mode-32,1) and head[6]==111 and head[12:15]==(w,h,spp),
            "Wrong device, missing frame or stale dimensions")
    gpu,npu,count=map(int,head[7:10])
    require(gpu>0 and npu==0, "Mixed or missing device execution")
    require(count==struct.unpack('<f',struct.pack('<f',((w*h+575)//576)*576*spp))[0], "Incomplete sample coverage")
    payload=memoryview(raw)[2080*4:]
    pix=payload.cast('f')
    require(all(map(math.isfinite,pix)), "Nonfinite pixel")
    require(all((0<=a<=1) if transparent else a==1 for a in pix[3::4]),"Invalid alpha")
    return payload,dict(gpu_calls=gpu,npu_calls=npu,samples=w*h*spp,padded_samples=count,
                        rgba=hashlib.sha256(payload).hexdigest())

def render(engine, graph):
    try:
        from .mc_export import export_evaluated
        from .mc_transport import submit, TARGET
        from . import mc_transport
        s=graph.scene_eval
        choice=s.cycles.device
        require(choice in MODES and s.render.engine=='CYCLES' and graph.mode=='RENDER'
                and not engine.is_preview,"Choose Maleoon GPU explicitly for Cycles final frames")
        require(not any(a.split('=',1)[0]=='--cycles-device' for a in sys.argv),
                "Conflicting command-line device override")
        require(not s.cycles.use_adaptive_sampling and not s.cycles.use_denoising,
                "Use fixed sampling without denoising")
        require(not (s.render.use_compositing and s.use_nodes) and not
                (s.render.use_sequencer and s.sequence_editor), "Disable compositing and sequencing")
        require(len(s.view_layers)==1 and s.view_layers[0].use and s.view_layers[0].use_pass_combined
                and not s.view_layers[0].material_override, "Single unmodified Combined layer required")
        require(not engine.test_break(),"Cancelled")
        t=time.monotonic()
        packet,info=export_evaluated(graph)
        w,h,n=validate_input(packet,info)
        raw=submit(MODES[choice],packet,w,h,n)
        rgba,stats=validate_film(raw,MODES[choice],w,h,n,s.render.film_transparent)
        require(not engine.test_break(),"Cancelled after device work")
        for y in range(0,h,32):
            height=min(h-y,32)
            result=engine.begin_result(0,y,w,height)
            completed=False
            try:
                combined=result.layers[0].passes["Combined"]
                chunk=rgba[16*y*w:16*(y+height)*w]
                combined.rect=chunk.cast("f",shape=(w*height,4)).tolist()
                require(not engine.test_break(),"Cancelled during readback")
                completed=True
            finally:
                engine.end_result(result,cancel=not completed)
        print("MC51_DONE",json.dumps(dict(target=TARGET,device=choice,queue=mc_transport.receipt,packet=info["sha"],
              width=w,height=h,spp=n,elapsed_s=time.monotonic()-t,**stats)),flush=True)
    except Exception as exc:
        print("MC51_FAIL",type(exc).__name__,str(exc),flush=True)
        engine.report({'ERROR'}, "Cycles device rejected frame: "+str(exc))

