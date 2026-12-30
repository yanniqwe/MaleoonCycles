# SPDX-License-Identifier: GPL-3.0-or-later
"""Only the loaded upstream _cycles extension can submit a device frame."""
import os, tempfile, threading
TARGET='OHOS-Cycles-Device'
_lock=threading.Lock()
receipt=None

def submit(mode,packet,w,h,n):
    global receipt
    if mode!=34:raise RuntimeError("Select Maleoon alone")
    import _cycles
    cache=os.environ.get("MC51_APP_CACHE","")
    if not os.path.isabs(cache) or not os.path.isdir(cache):
        raise RuntimeError("Missing application cache directory")
    with _lock:
        receipt=None
        if _cycles.maleoon_api!=1:
            raise RuntimeError("Cycles module does not support the Maleoon queue")
        rows=_cycles.available_devices("MALEOON")
        if len(rows)!=1 or tuple(rows[0][1:3])!=('MALEOON','MALEOON'):
            raise RuntimeError("A single Vulkan Maleoon device is required")
        with tempfile.TemporaryDirectory(prefix='cycles-',dir=cache) as base:
            before=_cycles.maleoon_counts()
            raw=_cycles.maleoon_render(mode,base,packet)
            after=_cycles.maleoon_counts()
        if tuple(b-a for a,b in zip(before,after))!=(1,1,1):
            raise RuntimeError("Missing Cycles device creation or queue completion")
        receipt=dict(module=_cycles.__name__,device_type=rows[0][1],api=_cycles.maleoon_api,before=before,after=after)
        return raw

