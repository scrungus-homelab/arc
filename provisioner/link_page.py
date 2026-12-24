"""Server-rendered GitHub settings, using the dashboard theme without client JS."""
from datetime import datetime, timezone
from html import escape

ASSETS = {
    "dashboard.css": "text/css",
    "github.css": "text/css",
    "inter-latin-400-normal.woff2": "font/woff2",
    "mono-license.txt": "text/plain",
    "inter-license.txt": "text/plain",
    **{f"ibm-plex-mono-latin-{w}-normal.woff2": "font/woff2" for w in (400, 500, 600)},
}

REPO = """<svg aria-hidden="true" viewBox="0 0 20 20" width="18" height="18">
<path d="M4 15V4a2 2 0 0 1 2-2h10v12H6a2 2 0 0 0 0 4h10v-4M8 2v12"/></svg>"""
EXTERNAL = """<svg aria-hidden="true" viewBox="0 0 16 16" width="15" height="15">
<path d="M3 13 13 3M4 3h9v9"/></svg>"""


def page(info, slug, failed=False):
    linked = bool(info.get("login"))
    label = "Verification failed" if failed else "Linked" if linked else "Not linked"
    account = "@" + escape(info["login"]) if linked else "GitHub account"
    action = "Refresh repositories" if linked else "Connect GitHub"
    if failed:
        action = "Try again"
        help_text = "ARC couldn’t verify your account. Sign in to GitHub with the same account and retry."
    elif linked:
        stamp = datetime.fromtimestamp(info["observed"], timezone.utc).strftime("%d %b %Y · %H:%M UTC")
        help_text = "Last verified " + stamp
    else:
        help_text = "Verify your GitHub account to use personal repositories in ARC."
    names = info.get("projects", [])
    items = "".join(
        f'<li><a href="https://github.com/{escape(name)}" target="_blank" rel="noopener noreferrer">'
        f'{REPO}<span>{escape(name)}</span>{EXTERNAL}</a></li>' for name in names
    )
    if items:
        inventory = f'<ul>{items}</ul>'
    else:
        note = ("Choose repositories on GitHub, then refresh this list." if linked else
                "Your selected repositories will appear here after verification.")
        inventory = f'<div class="empty">{REPO}<h3>No verified repositories</h3><p>{note}</p></div>'
    app = "https://github.com/apps/" + escape(slug) + "/installations/new"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GitHub · ARC</title>
<link rel="stylesheet" href="/_arc/github/assets/dashboard.css">
<link rel="stylesheet" href="/_arc/github/assets/github.css">
</head><body>
<header class="mast"><h1><b>A</b> ARC <span>Autonomous Research Centre</span></h1>
<a class="back" href="/">← Dashboard</a></header>
<main class="github">
<div class="title"><h2>GitHub</h2><span class="health{' failed' if failed else ' ready' if linked else ''}" role="status">{label}</span></div>
<section class="account">
<svg class="branch" aria-hidden="true" width="36" height="36" viewBox="0 0 36 36">
<path d="M9 9v18m0-3C9 15 27 23 27 9"/><circle cx="9" cy="6" r="3"/><circle cx="27" cy="6" r="3"/><circle cx="9" cy="30" r="3"/></svg>
<div><h3>{account}</h3><p>{help_text}</p></div>
<a class="primary" href="/_arc/github/connect">{action} {EXTERNAL}</a></section>
<div class="columns">
<section><h3 class="bar">Personal repositories <span>{len(names)}</span></h3>{inventory}</section>
<section><h3 class="bar">Repository access</h3>
<div class="actions">
<a href="{app}" rel="noopener noreferrer" target="_blank">Choose repositories {EXTERNAL}</a>
<a href="https://github.com/new" rel="noopener noreferrer" target="_blank">Create on GitHub {EXTERNAL}</a>
<p>On GitHub, choose <strong>Only select repositories</strong>. After changing access, return here and {'refresh the list' if linked else 'connect your account'}.</p>
</div></section></div>
<footer>Linking a repository won’t start a campaign. ARC checks project review and Git access separately.</footer>
</main></body></html>"""
