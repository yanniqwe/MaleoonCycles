// SPDX-License-Identifier: GPL-3.0-or-later
// Compiled into _cycles. The verification extension uses the same function.
#pragma once
#include <Python.h>
#include <cmath>
#include <cstring>
#include <mutex>

extern "C" int mc_cycles_v1(const void *, size_t, float *, size_t);

namespace {
#ifdef MC_EXTENSION
std::mutex extension_driver;
#endif

PyObject *mc_render_packet(PyObject *, PyObject *packet)
{
  Py_ssize_t bytes;
  char *data;
  if (PyBytes_AsStringAndSize(packet, &data, &bytes) < 0) {
    return nullptr;
  }
  if (bytes < 62 * 4 || bytes > 131102 * 4 || bytes % 4 || std::memcmp(data, "MCINPUT1", 8)) {
    return PyErr_Format(PyExc_ValueError, "Invalid Vulkan scene packet");
  }
  float size[2];
  std::memcpy(size, data + 24, sizeof(size));
  if (!(size[0] >= 1 && size[0] <= 256 && size[1] >= 1 && size[1] <= 144) ||
      std::trunc(size[0]) != size[0] || std::trunc(size[1]) != size[1]) {
    return PyErr_Format(PyExc_ValueError, "Invalid Vulkan frame dimensions");
  }
  const size_t words = 32 + 4 * size_t(size[0]) * size_t(size[1]);
  PyObject *result = PyBytes_FromStringAndSize(nullptr, Py_ssize_t(words * sizeof(float)));
  if (!result) return nullptr;
  float *out = reinterpret_cast<float *>(PyBytes_AsString(result));
  int status = -1;
  // Keep the immutable argument alive and never publish partial output.
  Py_BEGIN_ALLOW_THREADS
  try {
#ifdef MC_EXTENSION
    std::lock_guard<std::mutex> lock(extension_driver);
#endif
    status = mc_cycles_v1(data, size_t(bytes / 4), out, words);
  }
  catch (...) {
    status = 11;
  }
  Py_END_ALLOW_THREADS
  if (status != 0) {
    Py_DECREF(result);
    return PyErr_Format(PyExc_RuntimeError, "Local Vulkan device failed (%d)", status);
  }
  return result;
}
}  // namespace
