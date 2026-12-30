// SPDX-License-Identifier: GPL-3.0-or-later
// Desktop test of the packet binding without replacing the prebuilt _cycles.
#include "mc_python.h"
#include "device/device.h"

static PyObject *available(PyObject *, PyObject *name)
{
  if (!PyUnicode_Check(name) || PyUnicode_CompareWithASCIIString(name, "VK_LOCAL") != 0) {
    return PyErr_Format(PyExc_ValueError, "Only the desktop verification device is compiled");
  }
  try {
    using namespace ccl;
    std::lock_guard<std::mutex> lock(extension_driver);
    const auto devices = Device::available_devices(DEVICE_MASK_VK_LOCAL);
    if (devices.size() != 1 || devices.front().type != DEVICE_VK_LOCAL) return PyTuple_New(0);
    const auto &d = devices.front();
    return Py_BuildValue("((sssOOOOO))", d.description.c_str(), "VK_LOCAL", d.id.c_str(),
                         Py_False, Py_False, Py_False, Py_False, Py_False);
  }
  catch (...) {
    return PyErr_Format(PyExc_RuntimeError, "Vulkan enumeration failed");
  }
}

static PyMethodDef methods[] = {
    {"available_devices", available, METH_O, nullptr},
    {"mc_render", mc_render_packet, METH_O, nullptr},
    {nullptr, nullptr, 0, nullptr},
};
static PyModuleDef module = {PyModuleDef_HEAD_INIT, "_mc_verify", nullptr, -1, methods};

PyMODINIT_FUNC PyInit__mc_verify()
{
  return PyModule_Create(&module);
}
