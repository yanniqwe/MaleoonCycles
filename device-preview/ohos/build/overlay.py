# SPDX-License-Identifier: GPL-3.0-or-later
"""Emit only the modified Cycles add-on files to a new directory."""
from pathlib import Path
import argparse,ast,hashlib
here=Path(__file__).resolve().parent

def change(text,key,value):
    if text.count(key)!=1:raise ValueError("Check Blender sources for "+key)
    return text.replace(key,value)

def emit(src,out):
    out.mkdir(parents=True,exist_ok=False)
    def read(k):return (src/k).read_text('utf-8')
    def write(k,txt):
        ast.parse(txt)
        (out/k).write_text(txt,encoding="utf-8")
    props=read("properties.py")
    start=props.index("enum_devices = (")
    end=props.index("\n)",start)
    if 'MALEOON' in props or props[start:end].count("('")!=2:raise ValueError("Use stock add-on")
    prefix=""
    props=props[:end]+f'''
    ('MALEOON', "{prefix}Maleoon GPU", "Cycles Session on the GPU only", 34),'''+props[end:]
    props=change(props, '''    ('GPU', "GPU Compute",
        "Use GPU compute device for rendering, configured in the system tab in the user preferences"),
''','''    ('GPU', "GPU Compute (unavailable)", "Choose Maleoon GPU explicitly", 1),
''')
    write("properties.py",props)
    ui=change(read("ui.py"),"col.active = show_device_active(context)",
              "col.active = cscene.device in {'MALEOON','GPU','CPU'} or show_device_active(context)")
    write("ui.py",ui)
    init=change(read("__init__.py"),'class CyclesRender(', 'from . import mc_session\n\n\nclass CyclesRender(')
    init=change(init,'    def update(self, data, depsgraph):','''    def update(self, data, depsgraph):
        if mc_session.selected(depsgraph):
            if self.session:
                engine.free(self)
                self.session = None
            return''')
    init=change(init,'        engine.render(self, depsgraph)','''        if mc_session.selected(depsgraph):
            return mc_session.render(self, depsgraph)
        engine.render(self, depsgraph)''')
    for method in ('bake(self, depsgraph, obj, pass_type, pass_filter, width, height)',
                   'view_update(self, context, depsgraph)','view_draw(self, context, depsgraph)'):
        part='    def '+method+':'
        init=change(init,part,part+'''
        if mc_session.selected(depsgraph):
            return self.report({'ERROR'}, "This Cycles device supports final frames only")''')
    write("__init__.py",init)
