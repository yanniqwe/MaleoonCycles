# SPDX-License-Identifier: GPL-3.0-or-later
"""Register the upstream Cycles add-on against the packaged OHOS C++ module."""
import bpy,sys,importlib,importlib.util,importlib.machinery
import os,traceback

class _CyclesBinary:
    @staticmethod
    def find_spec(fullname,path=None,target=None):
        if fullname!='_cycles': return None
        loader=importlib.machinery.ExtensionFileLoader(fullname,'/data/storage/el1/bundle/libs/arm64/lib_cycles.so')
        return importlib.util.spec_from_loader(fullname,loader)

binary=None
status='pending'
def _enable():
    global binary,status
    try:
        import addon_utils
        if '_cycles' not in sys.modules:
            sys.meta_path.insert(0,_CyclesBinary)
            try: binary=importlib.import_module('_cycles')
            finally: sys.meta_path.remove(_CyclesBinary)
        else:
            binary=sys.modules['_cycles']
        if getattr(binary,'maleoon_api',None)!=1 or not callable(getattr(binary,'maleoon_render',None)):
            raise RuntimeError('Loaded Cycles module lacks the native Maleoon queue')
        def fail(exc): raise exc
        if not hasattr(bpy.types.Scene,'cycles'):
            mod=addon_utils.enable('cycles',default_set=True,persistent=True,handle_error=fail)
            if mod is None: raise RuntimeError('Cycles add-on unavailable')
        if not hasattr(bpy.types.Scene,'cycles'): raise RuntimeError('Cycles RNA settings missing')
        status='registered'
        print('MC_NATIVE_REGISTERED',bpy.app.version[:3],binary.maleoon_api,flush=True)
    except Exception as e:
        status=type(e).__name__+' '+str(e)[:350]
        print('MC_NATIVE_FAIL',status,flush=True)
        traceback.print_exc()
        def draw(self,context):
            self.layout.label(text='Cycles unavailable: '+status[:110],icon='ERROR')
        try:bpy.context.window_manager.popup_menu(draw,title='Cycles Lab',icon='ERROR')
        except Exception:pass
    return None

def register():
    bpy.app.timers.register(_enable,first_interval=.12,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(_enable):bpy.app.timers.unregister(_enable)

