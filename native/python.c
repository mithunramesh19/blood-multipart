// The Python module blood_multipart._blood: a thin layer over native/bridge.blood.
// All parsing happens in Blood. This file only turns its records into Python objects.
// It uses Python's stable interface, so one build works on Python 3.11 and later.
#define Py_LIMITED_API 0x030B0000
#include <Python.h>
#include <stdint.h>
#include "bridge.h"

// Keep these numbers in step with native/bridge.blood.
enum { EVENT = 4, PIECE = 12, RECORDS = 32 };
enum { FLAGS, END, BODY, LINES = 4, NAME = 6, FILENAME = 8, TYPE = 10 };
enum { BEGINS = 1, REFUSED = 16 };

// Other threads may run while Blood reads more than this. Below it, letting go of
// Python's lock would cost more than it gives.
enum { LONG_READ = 1 << 16 };

typedef uint64_t (*reader)(uint64_t, const uint8_t *, size_t, uint64_t, uint64_t *, size_t);

static PyObject *failed(void) {
    return PyErr_Format(PyExc_RuntimeError, "The Blood parser failed (trap %d)", blood_last_trap_code());
}

// Arguments: parser, bytes, start. Fills out and returns the words written, or -1.
static Py_ssize_t read_records(reader read, PyObject *const *args, Py_ssize_t count,
                               uint64_t *out, size_t room, char **data, Py_ssize_t *size) {
    if (count != 3) {
        PyErr_SetString(PyExc_TypeError, "Expected a parser, bytes and a start position");
        return -1;
    }
    uint64_t id = PyLong_AsUnsignedLongLong(args[0]);
    Py_ssize_t start = PyLong_AsSsize_t(args[2]);
    if (PyErr_Occurred() || PyBytes_AsStringAndSize(args[1], data, size) < 0) return -1;
    if (start == *size) return 0;
    uint64_t words;
    if (*size - start > LONG_READ) {
        // The caller's reference keeps the bytes alive, and bytes never change.
        PyThreadState *state = PyEval_SaveThread();
        words = read(id, (const uint8_t *)*data, (size_t)*size, (uint64_t)start, out, room);
        PyEval_RestoreThread(state);
    } else {
        words = read(id, (const uint8_t *)*data, (size_t)*size, (uint64_t)start, out, room);
    }
    if (words == 0) {
        failed();
        return -1;
    }
    return (Py_ssize_t)words;
}

// Store item, which may be NULL after an error, in tuple. Return false on error.
static int put(PyObject *tuple, Py_ssize_t at, PyObject *item) {
    return item != NULL && PyTuple_SetItem(tuple, at, item) == 0;
}

static PyObject *none(void) {
    Py_INCREF(Py_None);
    return Py_None;
}

static PyObject *text(const char *data, const uint64_t *span) {
    if (span[0] == 0) return none();
    return PyUnicode_DecodeUTF8(data + span[0], (Py_ssize_t)(span[1] - span[0]), "replace");
}

// events(parser, data, start) -> [(kind, end, a, b), ...]
static PyObject *events(PyObject *self, PyObject *const *args, Py_ssize_t count) {
    (void)self;
    uint64_t out[EVENT * RECORDS];
    char *data;
    Py_ssize_t size;
    Py_ssize_t words = read_records(mp_batch, args, count, out, EVENT * RECORDS, &data, &size);
    PyObject *list = words < 0 ? NULL : PyList_New(words / EVENT);
    for (Py_ssize_t i = 0; list && i < words; i += EVENT) {
        PyObject *tuple = PyTuple_New(EVENT);
        int ok = tuple != NULL;
        for (int k = 0; ok && k < EVENT; k++) ok = put(tuple, k, PyLong_FromUnsignedLongLong(out[i + k]));
        if (!ok) {
            Py_XDECREF(tuple);
            Py_CLEAR(list);
        } else {
            PyList_SetItem(list, i / EVENT, tuple);
        }
    }
    return list;
}

// pieces(parser, data, start) -> [(flags, end, body, lines, name, filename, type), ...]
// body and lines are bytes. The rest is text or None. A refused piece has the problem's
// number as its body.
static PyObject *pieces(PyObject *self, PyObject *const *args, Py_ssize_t count) {
    (void)self;
    uint64_t out[PIECE * RECORDS];
    char *data;
    Py_ssize_t size;
    Py_ssize_t words = read_records(mp_pieces, args, count, out, PIECE * RECORDS, &data, &size);
    PyObject *list = words < 0 ? NULL : PyList_New(words / PIECE);
    for (Py_ssize_t i = 0; list && i < words; i += PIECE) {
        const uint64_t *piece = out + i;
        uint64_t body = piece[BODY], length = piece[BODY + 1] - body;
        PyObject *content;
        if (piece[FLAGS] & REFUSED) {
            content = PyLong_FromUnsignedLongLong(body);
        } else if (length == (uint64_t)size) {
            // The whole chunk is file content. Pass it on without a copy.
            content = args[1];
            Py_INCREF(content);
        } else {
            content = PyBytes_FromStringAndSize(data + body, (Py_ssize_t)length);
        }
        PyObject *tuple = PyTuple_New(7);
        int ok = tuple != NULL && put(tuple, 0, PyLong_FromUnsignedLongLong(piece[FLAGS]));
        ok = ok && put(tuple, 1, PyLong_FromUnsignedLongLong(piece[END]));
        if (ok) {
            ok = put(tuple, 2, content);
        } else {
            Py_XDECREF(content);
        }
        if (piece[FLAGS] & BEGINS) {
            ok = ok && put(tuple, 3, PyBytes_FromStringAndSize(data + piece[LINES],
                                                              (Py_ssize_t)(piece[LINES + 1] - piece[LINES])));
            ok = ok && put(tuple, 4, text(data, piece + NAME));
            ok = ok && put(tuple, 5, text(data, piece + FILENAME));
            ok = ok && put(tuple, 6, text(data, piece + TYPE));
        } else {
            for (int k = 3; ok && k < 7; k++) ok = put(tuple, k, none());
        }
        if (!ok) {
            Py_XDECREF(tuple);
            Py_CLEAR(list);
        } else {
            PyList_SetItem(list, i / PIECE, tuple);
        }
    }
    return list;
}

// new(boundary, max_header_count, max_header_size) -> parser
static PyObject *new_parser(PyObject *self, PyObject *args) {
    (void)self;
    PyObject *value;
    char *boundary;
    Py_ssize_t size;
    unsigned long long headers, header_size;
    // "y#" would be shorter, but built on 3.13 it fails on 3.11 and 3.12.
    if (!PyArg_ParseTuple(args, "SKK", &value, &headers, &header_size)) return NULL;
    if (PyBytes_AsStringAndSize(value, &boundary, &size) < 0) return NULL;
    uint64_t id = mp_new((const uint8_t *)boundary, (size_t)size, headers, header_size);
    return id ? PyLong_FromUnsignedLongLong(id) : failed();
}

// close(parser) -> False if it was already closed
static PyObject *close_parser(PyObject *self, PyObject *id) {
    (void)self;
    uint64_t value = PyLong_AsUnsignedLongLong(id);
    return PyErr_Occurred() ? NULL : PyBool_FromLong((long)mp_close(value));
}

// finished(parser) -> True once the closing boundary has been read
static PyObject *finished(PyObject *self, PyObject *id) {
    (void)self;
    uint64_t value = PyLong_AsUnsignedLongLong(id);
    return PyErr_Occurred() ? NULL : PyBool_FromLong((long)mp_finished(value));
}

static PyMethodDef methods[] = {
    {"new", new_parser, METH_VARARGS, NULL},
    {"events", (PyCFunction)(void (*)(void))events, METH_FASTCALL, NULL},
    {"pieces", (PyCFunction)(void (*)(void))pieces, METH_FASTCALL, NULL},
    {"finished", finished, METH_O, NULL},
    {"close", close_parser, METH_O, NULL},
    {NULL, NULL, 0, NULL},
};

static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "_blood", NULL, 0, methods, NULL, NULL, NULL, NULL};

PyMODINIT_FUNC PyInit__blood(void) {
    return PyModuleDef_Init(&module);
}
