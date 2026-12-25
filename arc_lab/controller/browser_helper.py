"""Run on the browser computer with Python 3. No external connections or files."""

import http.server
import time

BRIDGE = r"""
const origin = location.hash.slice(1)
if (opener && /^https:\/\/u[a-f0-9]{19}\.arc\.lab$/.test(origin)) {
  const channel = new BroadcastChannel("arc-codex")
  let state = ""
  addEventListener("message", event => {
    if (event.origin === origin && event.source === opener && event.data?.state) {
      state = event.data.state
      document.querySelector("p").textContent = "Keep this window open. Return to ARC and click Sign in with ChatGPT."
      opener.postMessage({ready:state}, origin)
    }
  })
  channel.onmessage = ({data}) => {
    if (state && data.state === state && data.code) {
      opener.postMessage({state,code:data.code}, origin)
      state = ""
      channel.close()
      window.close()
    }
  }
  opener.postMessage({bridge:true}, origin)
}
"""
RETURN = r"""
const query = new URLSearchParams(location.search)
history.replaceState(null,"","/done")
if (query.get("state") && query.get("code")) {
  const channel = new BroadcastChannel("arc-codex")
  channel.postMessage({state:query.get("state"),code:query.get("code")})
  channel.close()
  document.querySelector("p").textContent = "Return to ARC to check the connection. You can close this tab."
} else {
  document.querySelector("p").textContent = "Sign-in was cancelled or denied. Return to ARC and cancel this attempt."
}
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.partition("?")[0]
        if self.headers.get_all("Host") != ["127.0.0.1:1455"] or path not in (
            "/bridge",
            "/auth/callback",
        ):
            self.send_error(404)
            return
        script = BRIDGE if path == "/bridge" else RETURN
        body = (
            "<!doctype html><title>ARC sign-in</title><p>Waiting for the ARC tab. Keep this window open.</p><script>"
            + script
            + "</script>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    try:
        with http.server.ThreadingHTTPServer(("127.0.0.1", 1455), Handler) as server:
            server.timeout = 1
            until = time.monotonic() + 300
            print(
                "Ready. Return to ARC and open the helper. Press Ctrl+C when connected. Exits after five minutes."
            )
            while time.monotonic() < until:
                server.handle_request()
    except KeyboardInterrupt:
        pass
    except OSError:
        raise SystemExit(
            "Port 1455 unavailable. Close other Codex login attempts first."
        )
