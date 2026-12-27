"""TLS pass-through for the isolated subscription namespace."""

import ipaddress
import selectors
import signal
import socket
import socketserver

HOSTS = {"chatgpt.com", "auth.openai.com"}


class Tunnel(socketserver.StreamRequestHandler):
    rbufsize = 0

    def handle(self):
        self.request.settimeout(10)
        try:
            verb, target, version = self.rfile.readline(512).decode("ascii").split()
            host, port = target.split(":")
            if (
                verb != "CONNECT"
                or port != "443"
                or version not in ("HTTP/1.0", "HTTP/1.1")
            ):
                return
            auth = ""
            for _ in range(20):
                line = self.rfile.readline(2048)
                if not line.endswith(b"\r\n"):
                    return
                if line.lower().startswith(b"proxy-authorization:"):
                    auth = line.split(b":",1)[1].strip().decode("ascii")
                if line == b"\r\n":
                    break
            else:
                return
            if host not in HOSTS:
                from .egress import allows
                if not allows(host, auth):
                    return
            ip = socket.gethostbyname(host)
            address = ipaddress.ip_address(ip)
            if not address.is_global or address.is_multicast or address.is_reserved:
                return
            with socket.create_connection((ip, 443), timeout=8) as remote:
                self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                with selectors.DefaultSelector() as sel:
                    sel.register(remote, selectors.EVENT_READ, self.request)
                    sel.register(self.request, selectors.EVENT_READ, remote)
                    while events := sel.select(360):
                        for key, _ in events:
                            packet = key.fileobj.recv(65536)
                            if not packet:
                                return
                            key.data.sendall(packet)
        except (ValueError, OSError):
            return


def main():
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    # Stop accepting new tunnels on TERM. server_close joins existing handlers
    # within the pod's unchanged termination grace period.
    with socketserver.ThreadingTCPServer(("0.0.0.0", 3128), Tunnel) as server:
        server.timeout = 0.25
        while not stopping:
            server.handle_request()


if __name__ == "__main__":
    main()
