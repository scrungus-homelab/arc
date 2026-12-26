"""Script prefix for the synthetic App Server subprocess tests."""

HANDSHAKE = '''
assert sys.argv[-1] == "app-server"
def rpc(method, result):
    request=json.loads(input())
    assert request["method"]==method
    print(json.dumps(dict(id=request["id"],result=result)),flush=True)
    return request["params"]
rpc("initialize",{})
assert json.loads(input())["method"]=="initialized"
login=rpc("account/login/start",dict(type="chatgptAuthTokens"))
assert login["accessToken"]=="fixture" and "refreshToken" not in login
options=rpc("thread/start",dict(thread=dict(id="synthetic",cwd=str(Path.cwd()))))
assert options["ephemeral"] and options["model"]=="test" and options["approvalPolicy"]=="never"
prompt=rpc("turn/start",dict(turn=dict(id="turn")))["input"][0]["text"]
def emit(method,**params):
    print(json.dumps(dict(method=method,params=dict(threadId="synthetic",turnId="turn",**params))),flush=True)
'''
