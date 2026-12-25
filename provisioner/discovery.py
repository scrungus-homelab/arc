"""Project personal installations into the router. Never persist access tokens."""
import json
import time

from .github import personal_repository


class StaleRoutes(PermissionError):
    """An expired directory projection is not a revocation list."""


def pages(read, key=None):
    for page in range(1, 101):
        response = read(page)
        rows = response[key] if key else response
        if not isinstance(rows, list):
            raise ValueError("invalid GitHub response")
        yield from rows
        if len(rows) < 50:
            return
    raise ValueError("repository inventory incomplete")


def repositories(api, app, jwt, binding, item):
    install = item["id"]
    if type(install) is not int or install <= 0:
        raise ValueError("invalid installation")
    grant = api("POST", f"/app/installations/{install}/access_tokens", jwt,
                {"permissions": {"metadata": "read"}})
    token = grant["token"]
    try:
        if grant["permissions"] != {"metadata": "read"}:
            raise PermissionError("unexpected permissions")
        names = {}
        for repo in pages(lambda p: api("GET", f"/installation/repositories?per_page=50&page={p}",
                                        token), "repositories"):
            if repo["archived"] or repo["disabled"]:
                continue
            target = personal_repository(binding, item, repo, app)
            names[target.full_name] = vars(target)
        return names
    finally:
        api("DELETE", "/installation/token", token)


def inventory(bindings, app, jwt, api):
    by_id = {b.github: b for b in bindings.values()}
    if len(by_id) != len(bindings):
        raise ValueError("ambiguous mapping")
    result = {uid: dict(state="missing", projects=[]) for uid in bindings}
    if not bindings:
        return result
    for item in pages(lambda p: api("GET", f"/app/installations?per_page=50&page={p}", jwt)):
        account = item["account"]
        binding = by_id.get(account["id"])
        if not binding or account["type"] != "User" or item["app_id"] != app:
            continue
        if item["suspended_at"] is not None or item["repository_selection"] not in ("selected", "all"):
            result[binding.uid] = dict(state="restricted", projects=[])
            continue
        try:
            projects = repositories(api, app, jwt, binding, item)
            result[binding.uid] = dict(state="ready", login=account["login"], projects=sorted(projects), targets=projects,
                                       ids={name: str(t["repository"]) for name,t in projects.items()})
        except Exception as exc:
            print("Repository inventory unavailable", type(exc).__name__, flush=True)
            result[binding.uid] = dict(state="unavailable", projects=[])
    return result


def refresh(directory, bindings, app, jwt, load):
    from .publication import github
    started = int(time.time())
    projects = inventory(bindings, app, jwt, github)
    current = load()
    checked = {uid: entry for uid, entry in projects.items() if current.get(uid) == bindings[uid]}
    tmp = directory / "next.json"
    tmp.write_text(json.dumps(dict(issued=started, users=checked)))
    tmp.replace(directory / "repositories.json")
