#!/usr/bin/env bash
# Offline acceptance. Pass a verified minimal base and a cold input directory.
set -euo pipefail
: "${1:?pinned base}" "${2:?directory containing pinned tool archives}"
[[ $1 =~ @sha256:[0-9a-f]{64}$ ]]
python3 -B - "$1" "$2" <<'PY'
import sys
from pathlib import Path
from runner.environment.builder import Archive, compose, probe

base, source = sys.argv[1:]
assert probe(base, ["sh", "-ec", "! command -v node && ! command -v go && ! command -v rustc && test -z \"$(ls -A)\""]) == ""
archive = Archive("go", "1.27.5", 70771336, "174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91")
with compose(base, [(archive, Path(source) / "go.tar.gz")]) as image:
    for role in ("mastermind", "worker"):
        version = probe(image, ["/opt/environment/go/bin/go", "version"])
        assert version.strip() == "go version go1.27.5 linux/amd64", version
        print(role, image, version.strip())
    result = probe(image, ["sh", "-ec", """
test -z "$(ls -A)"
export PATH=/opt/environment/go/bin:/usr/bin:/bin GOMAXPROCS=2 GOTOOLCHAIN=local GOPROXY=off
go mod init example.invalid/cold
cat >cold_test.go <<'GO'
package cold
import ("testing"; "net/http"; "net/http/httptest")
func TestCold(t *testing.T) {
    r := httptest.NewRecorder()
    http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
        w.WriteHeader(204)
    }).ServeHTTP(r, httptest.NewRequest("GET", "/", nil))
    if r.Code != 204 { t.Fatal(r.Code) }
}
GO
go test -count=1 ./...
"""])
    assert "example.invalid/cold" in result, result
    print(result.strip())

node = Archive("node", "22.22.0", 48495246, "daae0238998d913e832f779fdd864a972fc0aac2499ebe1dad55282fa5062ede")
with compose(base, [(node, Path(source) / "node.tar.gz")]) as image:
    assert probe(image, ["/opt/environment/node/bin/node", "--version"]).strip() == "v22.22.0"
    result = probe(image, ["sh", "-ec", """
test -z "$(ls -A)"
test ! -e /opt/environment/go
echo 'import test from "node:test"; import assert from "node:assert/strict"; test("cold", () => assert.equal(3+4, 7))' > sample.test.mjs
/opt/environment/node/bin/node --test --test-reporter=tap sample.test.mjs
"""])
    assert "# pass 1" in result, result
    print("node", image, "passed")
PY
