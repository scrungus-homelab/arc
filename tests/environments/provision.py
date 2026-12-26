"""Offline MCP request, local activation and a sandboxed role probe."""

import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from arc_lab.controller.session import BASE as CODEX, environment_args
from arc_lab.environment_recipe import shell_environment
from runner.environment import provision
from runner.environment.builder import Archive, probe
from test_environment_dispatch import Dispatch


def rehearse():
    assert os.environ["ARC_TEST_POSTGRES"] == "1"
    trial = Dispatch("test_queue_and_pins")
    trial.base = os.environ["BASE"]
    fixtures = Path(os.environ["FIXTURES"])
    trial.setUp()
    db = trial.db
    tag = "localhost/arc-env-rehearsal-" + uuid4().hex

    def local(image, key):
        # Preserve the exact local image after the build context exits.
        assert db.info.transaction_status == 0
        data = subprocess.check_output(
            [
                "podman",
                "image",
                "inspect",
                image,
                "--format",
                '{{.Digest}} {{index .Labels "arc.environment.recipe"}}',
            ],
            text=True,
        )
        digest, label = data.strip().split()
        assert label == key and digest.startswith("sha256:")
        subprocess.run(["podman", "tag", image, tag], check=True)
        return digest.removeprefix("sha256:")

    try:
        with tempfile.TemporaryDirectory() as dest:
            go = Archive(
                "go",
                "1.27.5",
                70771336,
                "174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91",
            )
            name = provision.import_archive(
                db, trial.base, dest, go, fixtures / "go.tar.gz"
            )
            assert trial.call("environment.search", query="go")["tools"] == [name]
            target = trial.queue("Build an HTTP service", name)
            assert not trial.schedule.ready(db, "first")
            assert provision.run_one(db, "first", trial.base, dest, local) == "ready"
            assert trial.schedule.ready(db, "first")[0]["id"] == target
            for role in ("mastermind", "worker", "analist"):
                pin = trial.env.pin(db, "first", trial.base, role)
                assert pin["inventory"] == [name]
                image = tag + "@sha256:" + pin["userspace"]
                assert probe(
                    image,
                    [
                        *CODEX, *environment_args(None), "sandbox", "-P", "arc", "--",
                        "/opt/environment/go/bin/go", "version",
                    ],
                ).startswith("go version go1.27.5 ")
                print(role, pin["userspace"], "verified")
            assert "PASS" in probe(
                image,
                [
                    "/bin/sh",
                    "-ec",
                    'test -z "$(ls -A)" && mkdir -p /tmp/arc && exec "$@"',
                    "fixture",
                    *CODEX,
                    *environment_args(None),
                    "sandbox",
                    "-P",
                    "arc",
                    "--",
                    "/usr/bin/env",
                    "PATH=" + shell_environment(pin["inventory"])["PATH"],
                    "HOME=/tmp/arc",
                    "TMPDIR=/tmp/arc",
                    "sh",
                    "-ec",
                    """
export GOMAXPROCS=2 GOTOOLCHAIN=local GOPROXY=off
go mod init example.invalid/cold
echo 'package cold
import ("testing"; "net/http"; "net/http/httptest")
func TestCold(t *testing.T) {
 server:=httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter,_ *http.Request){w.WriteHeader(204)}))
 defer server.Close()
 r,err:=server.Client().Get(server.URL)
 if err!=nil {t.Fatal(err)}
 defer r.Body.Close()
 if r.StatusCode!=204 {t.Fatal(r.StatusCode)}
}' > cold_test.go
go test -count=1 -v ./...
""",
                ],
            )
            print("offline HTTP fixture passed")
    finally:
        trial.doCleanups()
        subprocess.run(["podman", "image", "rm", "--ignore", tag], check=False)


if __name__ == "__main__":
    rehearse()
