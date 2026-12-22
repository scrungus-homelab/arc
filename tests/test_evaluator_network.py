"""Keep permanent seccomp effects in a disposable interpreter."""

import subprocess
import sys
import unittest


@unittest.skipUnless(sys.platform == "linux", "Linux evaluator sandbox")
class NetworkTest(unittest.TestCase):
    def test_child_inherits_network_restriction(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                """
from arc_lab.controller.mounted import isolate_network
import subprocess, sys, socket
isolate_network()
a,b = socket.socketpair()
a.sendall(b'ok')
assert b.recv(2)==b'ok'
subprocess.run([sys.executable, '-c', '''
import socket, errno
for domain in (socket.AF_INET, socket.AF_INET6):
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        try:
            socket.socket(domain,kind).close()
        except PermissionError as exc:
            assert exc.errno == errno.EPERM
        else:
            raise AssertionError("child opened network socket")
'''], check=True)
""",
            ],
            check=True,
            timeout=15,
        )
