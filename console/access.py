"""Password-protected SOCKS5 and MTProto listeners using the tunnel gateway."""
import hashlib
import json
import os
import secrets
import socket
import threading
import time
from urllib.parse import urlencode

from . import ops, ui
from outlander import forward

LOCK = threading.Lock()
MTG_SHA = "fbefa155ac7d08c302ce0e6e6e22c61a3701e6e3feeb4547011e79ee9cf3e0a8"
LABEL = "outlander.proxy.id"


def directory():
    return ops.ROOT / "data/console/listeners"


def docker(method, path, body=None, allowed=(200, 201, 204)):
    status, data = ops._docker(method, path, body)
    if status not in allowed:
        raise ValueError("Docker " + str(status))
    return json.loads(data) if data else {}


def records():
    rows = []
    for path in sorted(directory().glob("*/entry.json")):
        row = json.loads(path.read_text())
        if row["id"] == path.parent.name and len(row["id"]) == 20 and all(c in "0123456789abcdef" for c in row["id"]):
            rows.append(row)
    return rows


def config(row, bind):
    host, port = ops._gateway()
    if row["kind"] == "mtproto":
        return (f'auto-update = false\nprefer-ip = "only-ipv4"\nsecret = "{row["secret"]}"\nbind-to = "{bind}:{row["port"]}"\n'
                f'[network]\nproxies = ["socks5://{host}:{port}"]\n')
    return json.dumps({
        "log": {"loglevel": "warning", "access": "none"},
        "inbounds": [{"listen": bind, "port": row["port"], "protocol": "socks",
                      "settings": {"auth": "password", "udp": False,
                                   "accounts": [{"user": row["user"], "pass": row["secret"]}]}}],
        "outbounds": [{"protocol": "socks", "settings": {"address": host, "port": port}}],
    })


def details(row):
    info = docker("GET", "/containers/ol-access-" + row["id"] + "/json", allowed=(200, 404))
    if "Id" not in info:
        return None
    if info["Config"]["Labels"].get(LABEL) != row["id"]:
        raise ValueError("Container mismatch")
    return info


def delete(row):
    info = details(row)
    if info:
        docker("DELETE", "/containers/" + info["Id"] + "?force=true")
    folder = directory() / row["id"]
    for file in ("config", "entry.json"):
        (folder / file).unlink(missing_ok=True)
    folder.rmdir()


def create(kind, port, name, *, bind="0.0.0.0"):
    if kind not in ("mtproto", "socks5") or not 1 <= port <= 65535:
        raise ValueError("Invalid protocol or port")
    if not any(c.get("enabled", True) for c in ops.inventory()["channels"]):
        raise ValueError("Enable an outbound first / ابتدا یک اوتباند فعال کنید")
    if port in {22, 2050, 8099, 10808, 10809, ops._gateway()[1]} or port in ops._reserved_ports() or any(r["port"] == port for r in records()):
        raise ValueError("Port reserved / پورت رزرو شده")
    for rule in forward.load(ops.ROOT).get("rules", []):
        ends = str(rule["listen"]).split("-")
        if ends[0].isdigit() and ends[-1].isdigit() and int(ends[0]) <= port <= int(ends[-1]):
            raise ValueError("Forwarded port / پورت فوروارد شده")
    with socket.socket() as sock:
        sock.bind((bind, port))
    tool = ops.ROOT / "data/console/proxy-tools/mtg"
    mt = kind == "mtproto"
    if mt and (not tool.is_file() or hashlib.sha256(tool.read_bytes()).hexdigest() != MTG_SHA):
        raise ValueError("Run scripts/install-mtg.sh / ابتدا MTG را نصب کنید")
    root = next(m["Source"] for m in docker("GET", "/containers/ol-console/json")["Mounts"]
                if m["Destination"] == "/repo")
    image = docker("GET", "/containers/ol-gateway/json")["Image"]
    ident = secrets.token_hex(10)
    row = dict(id=ident, name=name.strip()[:60] or f"{kind}-{port}", kind=kind, port=port,
               user="ol" + secrets.token_hex(4),
               secret=("ee" + secrets.token_hex(16) + "www.cloudflare.com".encode().hex()
                       if mt else secrets.token_urlsafe(20)))
    folder = directory() / ident
    folder.mkdir(mode=0o700, parents=True)
    filename = "/listener.toml" if mt else "/listener.json"
    mounts = [f"{root}/data/console/listeners/{ident}/config:{filename}:ro"]
    if mt:
        mounts.append(f"{root}/data/console/proxy-tools/mtg:/mtg:ro")
    cid = None
    try:
        (folder / "config").write_text(config(row, bind))
        os.chmod(folder / "config", 0o444)  # Bind only the file from its private directory.
        payload = {"Image": image, "User": "65532:65532", "Labels": {LABEL: ident},
                   "Cmd": ["run", filename] if mt else ["run", "-c", filename],
                   "HostConfig": {"Binds": mounts, "NetworkMode": "host", "ReadonlyRootfs": True,
                                  "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"],
                                  "LogConfig": {"Type": "json-file", "Config": {"max-size": "2m", "max-file": "2"}}}}
        if mt:
            payload["Entrypoint"] = ["/mtg"]
        cid = docker("POST", "/containers/create?name=ol-access-" + ident, payload)["Id"]
        docker("POST", f"/containers/{cid}/start")
        for _ in range(100 if mt else 30):
            time.sleep(.15)
            if not details(row)["State"]["Running"]:
                raise ValueError("Listener stopped / پروکسی اجرا نشد")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except OSError:
                continue
        else:
            raise ValueError("Listener timeout")
        docker("POST", f"/containers/{cid}/update", {"RestartPolicy": {"Name": "unless-stopped"}})
        (folder / "entry.json").write_text(json.dumps(row))
        return row
    except Exception:
        if cid:
            docker("DELETE", f"/containers/{cid}?force=true", allowed=(204, 404))
        (folder / "config").unlink(missing_ok=True)
        (folder / "entry.json").unlink(missing_ok=True)
        folder.rmdir()
        raise


def change(form):
    with LOCK:
        if form.get("action") == "add":
            create(form["kind"], int(form["port"]), form.get("name", ""))
        elif form.get("action") == "delete":
            delete(next(r for r in records() if r["id"] == form["id"]))
        else:
            raise ValueError("Invalid action")


def links(row, host):
    args = {"server": host, "port": row["port"]}
    if row["kind"] == "mtproto":
        return ["https://t.me/proxy?" + urlencode(dict(args, secret=row["secret"]))]
    return [f'socks5://{row["user"]}:{row["secret"]}@{host}:{row["port"]}',
            "https://t.me/socks?" + urlencode(dict(args, user=row["user"], **{"pass": row["secret"]}))]


def page(ctx):
    fa = ctx["lang"] == "fa"
    def tr(a, b):
        return a if fa else b
    esc = ui.esc
    csrf = ui.csrf_input(ctx["csrf"])
    title = tr("پروکسی‌ها", "Proxies")
    host = ctx["proxy_host"]
    active = [esc(c["tag"]) for c in ctx["channels"] if c["enabled"]]
    routes = " · ".join(active) or tr("بدون اوتباند فعال", "No enabled outbound")
    body = f"""<h1>{title}</h1>
    <p class="sub">{tr('انتخاب خودکار اوتباند', 'Automatic outbound selection')} · <bdi>{routes}</bdi></p>
    <div class="card"><form class="row" method="post" action="/access">{csrf}
    <input type="hidden" name="action" value="add">
    <div class="field"><label for="kind">{tr("نوع پروکسی","Type")}</label>
    <select name="kind" id="kind"><option value="socks5">SOCKS5 · TCP</option>
    <option value="mtproto">Telegram · MTProto</option></select></div>
    <div class="field"><label for="pname">{tr("نام دلخواه","Name")}</label>
    <input id="pname" name="name" maxlength="60" placeholder="proxy-1"></div>
    <div class="field"><label for="pport">{tr("پورت عمومی","Public port")}</label>
    <input class="mono" type="number" id="pport" name="port" required min="1" max="65535" placeholder="10880"></div>
    <button class="btn" {'disabled' if not active else ''}>{tr("ساخت پروکسی","Create proxy")}</button></form>
    <p class="tiny muted">{tr("رمز به‌صورت خودکار ساخته می‌شود. لینک‌ها خصوصی‌اند. SOCKS5 رمزنگاری داخلی ندارد.","Credentials are generated automatically. Keep links private. SOCKS5 has no built-in encryption.")}</p></div>"""
    items = records()
    if not items:
        body += f'<p class="muted">{tr("هنوز پروکسی نساخته‌اید.", "No proxies yet.")}</p>'
    for row in items:
        try:
            running = (details(row) or {}).get("State", {}).get("Running")
        except (ValueError, OSError, ops.DockerUnavailable):
            running = False
        state = tr("فعال","Running") if running else tr("متوقف","Stopped")
        body += f"""<section class="card" style="margin-top:14px">
        <div class="row"><bdi><b>{esc(row["name"])}</b></bdi>
        <span class="badge {'on' if running else 'off'}"><span class="dot"></span>{state}</span>
        <span class="mono">{row["kind"].upper()} · {esc(host)}:{row["port"]}</span>
        <form method="post" action="/access" style="margin-inline-start:auto" onsubmit="return confirm('{tr('پروکسی حذف شود؟','Delete proxy?')}')">
        {csrf}<input type="hidden" name="action" value="delete"><input type="hidden" name="id" value="{row['id']}">
        <button class="btn danger sm">{tr("حذف","Delete")}</button></form></div>"""
        for link in links(row, host):
            label = "Telegram" if link.startswith("https") else "SOCKS5"
            body += f"""<div class="row" style="margin-top:10px"><b>{label}</b>
            <input style="flex:1;min-width:120px" aria-label="{label}" class="mono" readonly value="{esc(link)}">
            <button type="button" class="btn sm ghost" data-copy>{tr("کپی","Copy")}</button></div>"""
        body += "</section>"
    body += """<script>document.querySelectorAll('[data-copy]').forEach(b=>b.onclick=async()=>{
      const i=b.previousElementSibling,old=b.textContent;i.select();
      try{if(navigator.clipboard)await navigator.clipboard.writeText(i.value);
      else if(!document.execCommand('copy'))throw Error();b.textContent='✓'}
      catch{b.textContent='Ctrl+C'}setTimeout(()=>b.textContent=old,1600)
    })</script>"""
    return ui.layout(title, body, "/proxies", ctx["flash"], ctx["lang"], ctx["csrf"])
