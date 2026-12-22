"""Subscription Job. Only the launcher may emit the result frame."""

import base64
import sys
from pathlib import Path

sys.path.insert(0, "/opt/arc")
from arc_lab.controller import session


def main():
    spec = session.unpack(base64.b64decode(sys.argv[1], validate=True))
    session.ENV["HTTPS_PROXY"] = "http://arc-provider:3128"
    if spec == {"probe": "diagnostics"}:
        from diagnostics import check

        record = check()
    else:
        record = session.execute(spec)
    message, frame = session.delivery(record)
    if frame:
        sys.stdout.buffer.write(frame)
        sys.stdout.buffer.flush()
    Path("/dev/termination-log").write_bytes(message)


if __name__ == "__main__":
    main()
