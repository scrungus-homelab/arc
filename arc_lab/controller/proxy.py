"""TLS pass-through for the isolated subscription namespace."""

import ipaddress
import selectors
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
                or host not in HOSTS
                or port != "443"
                or version not in ("HTTP/1.0", "HTTP/1.1")
            ):
                return
            for _ in range(20):
                if self.rfile.readline(1024) == b"\r\n":
                    break
            else:
                return
            ip = socket.gethostbyname(host)
            if not ipaddress.ip_address(ip).is_global:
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


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("0.0.0.0", 3128), Tunnel) as server:
        server.daemon_threads = True
        server.serve_forever()
