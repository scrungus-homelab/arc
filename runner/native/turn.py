"""Subscription Job. Only the launcher may emit the result frame."""

import base64
import sys
from pathlib import Path

sys.path.insert(0, "/opt/arc")
from arc_lab.controller import session


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "chat-v1":
        from arc_lab.controller import chat_session

        session.ENV["HTTPS_PROXY"] = "http://arc-provider:3128"
        try:
            chat_session.serve(sys.argv[2])
        except Exception:
            raise SystemExit(1) from None
        return
    if len(sys.argv) == 4 and sys.argv[1] == "login-v1":
        from arc_lab.controller import device

        session.ENV["HTTPS_PROXY"] = "http://arc-provider:3128"
        try:
            device.main(*sys.argv[2:])
        except Exception:
            # Never serialize provider exceptions into Job logs or termination data.
            raise SystemExit(1) from None
        return
    if len(sys.argv) == 3 and sys.argv[1] in ("refresh-v1", "models-v1"):
        from arc_lab.controller import renew

        session.ENV["HTTPS_PROXY"] = "http://arc-provider:3128"
        report = renew.model_report if sys.argv[1] == "models-v1" else renew.report
        Path("/dev/termination-log").write_bytes(report(sys.argv[2]))
        return
    if len(sys.argv) == 3 and sys.argv[1] == "mounted-v1":
        from arc_lab.controller import mounted

        with mounted.private_output():
            key = sys.argv[2]
            spec = mounted.read(key, ("mastermind", "worker"))
            session.ENV["HTTPS_PROXY"] = "http://arc-provider:3128"
            if "journal" in spec:
                record = session.journal_read(spec)
            else:
                record = session.execute(spec, mounted_key=key)
            Path("/dev/termination-log").write_bytes(mounted.write(key, record))
        return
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
