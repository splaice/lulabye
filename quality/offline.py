"""Run fixed-output file and capture tests with socket creation denied on Linux."""
import ctypes as c
import errno
import socket
import unittest


def deny_sockets():
    # Apply only to this disposable test process and its descendants.
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_load.argtypes = [c.c_void_p]
    lib.seccomp_release.argtypes = [c.c_void_p]
    allow, deny = 0x7FFF0000, 0x00050000 | errno.EPERM
    context = lib.seccomp_init(allow)
    if not context:
        raise RuntimeError("Cannot initialise offline test")
    try:
        number = lib.seccomp_syscall_resolve_name(b"socket")
        if number < 0 or lib.seccomp_rule_add(context, deny, number, 0) or lib.seccomp_load(context):
            raise RuntimeError("Cannot enforce offline test")
    finally:
        lib.seccomp_release(context)
    try:
        with socket.socket():
            raise RuntimeError("Offline test failed to deny socket creation")
    except PermissionError as error:
        if error.errno != errno.EPERM:
            raise


if __name__ == "__main__":
    deny_sockets()
    unittest.main(module=None, argv=[__file__, "test_verbatim.Verbatim.test_default_keeps_words",
                                    "test_invariants.Delivery.test_capture_routes_and_raw"])
