// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <Python.h>
#include <cstdint>
#include <cstring>
#include <dlfcn.h>

namespace mc51 {
using Render = int (*)(int, const char *, float *, size_t, const void *, size_t);

static Render session_entry() {return mc_dispatch;}

static PyObject *render(PyObject *, PyObject *args)
{
  int mode = 0;
  const char *base = nullptr;
  PyObject *packet = nullptr;
  if (!PyArg_ParseTuple(args, "isS:maleoon_render", &mode, &base, &packet)) {
    return nullptr;
  }
  if (mode != 34 || !base || base[0] != '/') {
    return PyErr_Format(PyExc_ValueError, "An explicit device and a private cache directory are required");
  }
  char *data = nullptr;
  Py_ssize_t size = 0;
  if (PyBytes_AsStringAndSize(packet, &data, &size) < 0) {
    return nullptr;
  }
  if (size < 256 || size > 4194304 || size % 16 || std::memcmp(data, "CY51XML1", 8)) {
    return PyErr_Format(PyExc_ValueError, "Invalid scene packet");
  }
  uint32_t h[6];
  std::memcpy(h, data + 8, sizeof(h));
  if (!h[0] || !h[1] || !h[2] || h[0] > 1920 || h[1] > 1080 || h[2] > 256 ||
      !h[3] || h[3] > uint32_t(size - 32) || ((h[3] + 47u) & ~15u) != uint32_t(size) ||
      h[4] || h[5]) {
    return PyErr_Format(PyExc_ValueError, "Invalid Cycles dimensions or input length");
  }
  for (size_t i = h[3] + 32u; i < size_t(size); ++i) {
    if (data[i]) return PyErr_Format(PyExc_ValueError, "Invalid packet padding");
  }
  Render fn = session_entry();
  if (!fn) {
    return PyErr_Format(PyExc_RuntimeError, "Cannot load the packaged ARM64 Cycles Session or its dependencies");
  }
  const size_t words = 2080u + 4u * h[0] * h[1];
  PyObject *frame = PyBytes_FromStringAndSize(nullptr, Py_ssize_t(words * sizeof(float)));
  if (!frame) return nullptr;
  char *dest = PyBytes_AsString(frame);
  if (!dest) {
    Py_DECREF(frame);
    return nullptr;
  }
  std::memset(dest, 0, words * sizeof(float));
  int status = -1;
  Py_BEGIN_ALLOW_THREADS
  try {
    status = fn(mode, base, reinterpret_cast<float *>(dest), words, data, size_t(size));
  }
  catch (...) {
    status = -1;
  }
  Py_END_ALLOW_THREADS
  if (status != 0) {
    Py_DECREF(frame);
    return PyErr_Format(PyExc_RuntimeError, "ARM64 Cycles Session returned %d", status);
  }
  float header[15];
  std::memcpy(header, dest, sizeof(header));
  const bool route = mode == 34 ? (header[7] > 0 && header[8] == 0) :
                                  (header[8] > 0 && header[7] == 0);
  const uint32_t padded = ((h[0]*h[1]+575u)/576u)*576u*h[2];
  if (!route || header[0] != 51 || header[1] != mode || header[2] != 0 ||
      header[3] != mode - 32 || header[4] != 1 || header[6] != 111 ||
      header[9] != float(padded) || header[12] != h[0] ||
      header[13] != h[1] || header[14] != h[2]) {
    Py_DECREF(frame);
    return PyErr_Format(PyExc_RuntimeError, "ARM64 Cycles Session rejected frame or device");
  }
  return frame;
}
} // namespace mc51

