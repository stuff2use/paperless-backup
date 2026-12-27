"""Runs the whole backup against a local SSH server with stand-ins for sudo and docker."""
import itertools
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import paramiko

import core
import texts

BASH = r"C:\Program Files\Git\bin\bash.exe" if os.name == "nt" else "bash"
PASSWORD = "secret ö'x"
extra, transports, failures = {}, [], []


def posix(path):
    return subprocess.check_output(["cygpath", "-u", path], text=True).strip() if os.name == "nt" else path


def check(name, ok, detail=""):
    print("ok  " if ok else "FAIL", name, detail)
    if not ok:
        failures.append(name)


def expect(name, key, call):
    try:
        call()
        check(name, False, "no error")
    except core.BackupError as e:
        check(name, e.key == key, e.key)


class Server(paramiko.ServerInterface):
    def check_auth_password(self, username, password):
        return paramiko.AUTH_SUCCESSFUL if password == PASSWORD else paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        return "password"

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED

    def check_channel_exec_request(self, channel, command):
        threading.Thread(target=run, args=(channel, command.decode()), daemon=True).start()
        return True


def run(channel, command):
    env = {**os.environ, "T": T, "RESERVE_KB": "1", "FAKE_PASSWORD": PASSWORD, "LC_ALL": "C.UTF-8", **extra}
    p = subprocess.Popen([BASH, "-c", f'export PATH="{BIN}:$PATH"; ' + command], stdin=-1, stdout=-1, stderr=-1, env=env)

    def feed():
        while data := channel.recv(65536):
            p.stdin.write(data)
            p.stdin.flush()
        p.stdin.close()

    def errors():
        while data := p.stderr.read1(65536):
            channel.sendall_stderr(data)
    threading.Thread(target=feed, daemon=True).start()
    e = threading.Thread(target=errors, daemon=True)
    e.start()
    while data := p.stdout.read1(65536):
        channel.sendall(data)
    e.join(5)
    channel.send_exit_status(p.wait())
    channel.close()


def serve():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(9)
    key = paramiko.RSAKey.generate(2048)

    def accept():
        while True:
            t = paramiko.Transport(listener.accept()[0])
            t.add_server_key(key)
            transports.append(t)
            t.start_server(server=Server(), event=threading.Event())
    threading.Thread(target=accept, daemon=True).start()
    return listener.getsockname()[1]


tmp = tempfile.mkdtemp(prefix="paperless-backup-test-")
for folder, content in (("originals", b"one"), ("archive", b"two")):
    os.makedirs(f"{tmp}/media/documents/{folder}/2020")
    with open(f"{tmp}/media/documents/{folder}/2020/Rechnung Füllung.pdf", "wb") as f:
        f.write(content)
for folder, file in (("data", "index"), ("project", "compose.yaml")):
    os.makedirs(f"{tmp}/{folder}")
    with open(f"{tmp}/{folder}/{file}", "w") as f:
        f.write("services:\n")
shutil.copytree(f"{HERE}/bin", f"{tmp}/bin")
for file in os.listdir(f"{tmp}/bin"):
    os.chmod(f"{tmp}/bin/{file}", 0o755)
T, BIN = posix(tmp), posix(f"{tmp}/bin")
core.REMOTE_DIR = T + "/nas"
script = core.script_content()
core.script_content = lambda: re.sub(rb'(?m)^export PATH=.*$', f'export PATH="{BIN}:$PATH"'.encode(), script)
known, asked = f"{tmp}/cfg/known_hosts", []
port = serve()


def connect(password=PASSWORD, accept=True, to=None):
    return core.Nas("127.0.0.1", to or port, "admin", password, known, lambda h, f: (asked.append(f), accept)[1])


def calls():
    with open(f"{tmp}/calls", encoding="utf-8") as f:
        text = f.read()
    os.remove(f"{tmp}/calls")
    return text


try:
    for key, values in texts.TEXTS.items():
        if re.findall(r"{\w+}", values[0]) != re.findall(r"{\w+}", values[1]):
            check("same placeholders", False, key)
    used = re.findall(r'BackupError\("(\w+)"', open(core.__file__, encoding="utf-8").read())
    check("every error has a text", set(used) <= set(texts.TEXTS), str(set(used) - set(texts.TEXTS)))
    for n in range(4):
        for parts in itertools.combinations(core.PARTS, n):
            texts.partial_hints("de", parts), texts.partial_hints("en", parts)

    expect("host key declined", "key_declined", lambda: connect(accept=False))
    expect("wrong password", "login_failed", lambda: connect("wrong"))
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    closed = s.getsockname()[1]
    s.close()
    expect("port closed", "no_connection", lambda: connect(to=closed))
    nas = connect()
    check("key asked once after confirming", len(asked) == 2)
    extra["FAKE_UID"] = "1026"
    expect("not an administrator", "no_admin", nas.check_root)
    extra.clear()
    nas.check_root()
    nas.install()

    contents = {"database": "database.dump", "documents": "media", "data": "data", "config": "compose.yaml"}
    for lang, parts in (("de", core.PARTS), ("en", ("database", "config")), ("en", ("documents",)), ("de", ("config",)), ("en", ("data",))):
        lines = []
        backup = nas.backup(parts, lang, lines.append)
        name = ",".join(parts)
        found = os.listdir(tmp + backup[len(T):])
        check(f"{name}: only selected parts", {p for p, f in contents.items() if f in found} == set(parts), str(sorted(found)))
        check(f"{name}: language", any(("RESULT: SUCCESS" if lang == "en" else "ERGEBNIS: ERFOLGREICH") in x for x in lines))
        log = calls()
        stops = parts != ("config",)
        check(f"{name}: stop and start", (("\nstop " in log) == stops) and (("\nstart " in log) == stops))
        check(f"{name}: test container removed", ("\nrun " in log) == ("\nrm " in log) == ("database" in parts))
        file, count = nas.download(backup, parts, f"{tmp}/pc", lambda *a: None)
        check(f"{name}: copy", count == (2 if "documents" in parts else 0) and ("-partial" in file) == (len(parts) < 4), os.path.basename(file))
        if parts == core.PARTS:
            full, full_name = file, backup.rsplit("/", 1)[1]

    raw = open(full, "rb").read()
    i = raw.find(b"one", raw.find(b"originals/2020/"))
    for suffix, data in ((".bad", raw[:i] + b"ONE" + raw[i + 3:]), (".cut", raw[:len(raw) // 2])):
        with open(full + suffix, "wb") as f:
            f.write(data)
    expect("altered copy", "copy_damaged", lambda: core.check_tar(full + ".bad", full_name, core.PARTS))
    try:
        core.check_tar(full + ".cut", full_name, core.PARTS)
        check("truncated copy", False)
    except core.BackupError as e:
        check("truncated copy", e.key in ("copy_damaged", "copy_incomplete"), e.key)

    for fail in ("stop", "dump", "restore", "count", "sum"):
        extra["FAIL"] = fail
        expect(f"failure: {fail}", "backup_failed", lambda: nas.backup(core.PARTS, "de", lambda x: None))
        check(f"failure: {fail}, Paperless started again", "\nstart " in calls())
    extra.clear()
    leaked = [f for d, _, fs in os.walk(f"{tmp}/nas") for f in fs if PASSWORD.encode() in open(os.path.join(d, f), "rb").read()]
    check("password not stored", not leaked and PASSWORD not in open(known).read())
    nas.close()
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("FAILED: " + ", ".join(failures) if failures else "all passed")
sys.stdout.flush()
os._exit(1 if failures else 0)
