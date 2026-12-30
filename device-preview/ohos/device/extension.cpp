// SPDX-License-Identifier: GPL-3.0-or-later
#include "blender/CCL_api.h"
#include <Python.h>
extern "C" int mc_dispatch(int,const char*,float*,size_t,const void*,size_t);
#include "session_maleoon.h"
extern "C" void mc_queue_counters(unsigned long long *);
static PyObject *queue_counts(PyObject *, PyObject *)
{
  unsigned long long a[3]{};
  mc_queue_counters(a);
  return Py_BuildValue("(KKK)",a[0],a[1],a[2]);
}
static PyMethodDef gpu_api[] = {
  {"maleoon_counts", queue_counts, METH_NOARGS, "C++ device creation, queue submissions, completed submissions"},
  {"maleoon_render", mc51::render, METH_VARARGS, "Submit current scene to the Cycles Maleoon device queue"},
  {nullptr, nullptr, 0, nullptr}
};
PyMODINIT_FUNC PyInit__cycles(void)
{
  PyObject *m=static_cast<PyObject *>(CCL_python_module_init());
  if(!m) return nullptr;
  if(PyModule_AddFunctions(m,gpu_api)<0 || PyModule_AddIntConstant(m,"maleoon_api",1)<0){
    Py_DECREF(m);return nullptr;
  }
  return m;
}

