"""Connection to the NAS and the backup procedure (no user interface)."""
import hashlib
import os
import shlex
import shutil
import sys
import tarfile
import threading
import time
import uuid

import paramiko

REMOTE_DIR = "/volume2/docker/paperless-backup"
PARTS = ("database", "documents", "data", "config")
BLOCK = 1 << 20


class BackupError(Exception):
    """An error for the user. `key` names a text in texts.py."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key, self.values = key, values


def script_content():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(base, "paperless-backup.sh"), "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


class _HostKeyPolicy(paramiko.MissingHostKeyPolicy):
    def __init__(self, ask, file):
        self.ask, self.file = ask, file

    def missing_host_key(self, client, hostname, key):
        if not self.ask(hostname, key.fingerprint):
            raise BackupError("key_declined")
        client.get_host_keys().add(hostname, key.get_name(), key)
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        client.save_host_keys(self.file)


class Nas:
    def __init__(self, host, port, user, password, known_hosts, ask):
        self._password = password
        self.client = paramiko.SSHClient()
        if os.path.exists(known_hosts):
            self.client.load_host_keys(known_hosts)
        self.client.set_missing_host_key_policy(_HostKeyPolicy(ask, known_hosts))
        try:
            self.client.connect(host, port=port, username=user, password=password, timeout=10,
                                banner_timeout=15, auth_timeout=20, allow_agent=False, look_for_keys=False)
        except paramiko.BadHostKeyException:
            raise BackupError("key_changed", file=known_hosts)
        except paramiko.AuthenticationException:
            raise BackupError("login_failed")
        except (paramiko.SSHException, EOFError):
            raise BackupError("not_ssh")
        except OSError:
            raise BackupError("no_connection")
        self.client.get_transport().set_keepalive(20)

    def close(self):
        self.client.close()

    def root(self, command, data=b""):
        """Start a command as root. The password is only sent through standard input."""
        channel = self.client.get_transport().open_session(timeout=20)
        channel.exec_command("sudo -k -S -p '' bash -c " + shlex.quote(command))

        def send():
            try:
                channel.sendall(self._password.encode() + b"\n" + data)
                channel.shutdown_write()
            except OSError:
                pass
        threading.Thread(target=send, daemon=True).start()
        return channel

    def root_text(self, command, data=b""):
        channel = self.root(command, data)
        errors = []
        reader = threading.Thread(target=lambda: errors.append(channel.makefile_stderr("rb").read()), daemon=True)
        reader.start()
        out = channel.makefile("rb").read()
        reader.join(10)
        return channel.recv_exit_status(), out.decode("utf-8", "replace"), b"".join(errors).decode("utf-8", "replace")

    def check_root(self):
        code, out, _ = self.root_text("id -u")
        if code != 0 or out.strip() != "0":
            raise BackupError("no_admin")

    def install(self):
        # sed drops everything before the first script line: if sudo does not ask
        # for the password, it must never end up in the file.
        script = shlex.quote(REMOTE_DIR + "/paperless-backup.sh")
        new = shlex.quote(REMOTE_DIR + "/paperless-backup.sh.new")
        code, _, err = self.root_text(
            f"set -e; umask 077; mkdir -p {shlex.quote(REMOTE_DIR)}; sed -n '/^#!\\/bin\\/bash/,$p' > {new}; "
            f"bash -n {new}; test -s {new}; mv -f {new} {script}", script_content())
        if code != 0:
            raise BackupError("install_failed", error=err.strip()[-300:])

    def backup(self, parts, lang, log):
        """Run the script independently of the connection. Returns the backup folder on the NAS."""
        run = uuid.uuid4().hex[:8]
        command = f"""cd {shlex.quote(REMOTE_DIR)} || exit 1
(trap '' HUP; exec bash ./paperless-backup.sh --parts {shlex.quote(",".join(parts))} --lang {shlex.quote(lang)} --run-id {run}) > start.log 2>&1 < /dev/null &
pid=$!
n=1
while :; do
  alive=1; kill -0 $pid 2>/dev/null || alive=0
  if head -n 1 STATUS.txt 2>/dev/null | grep -q {run}; then
    t=$(wc -l < STATUS.txt)
    if [ "$t" -gt "$n" ]; then sed -n "$((n+1)),${{t}}p" STATUS.txt; n=$t; fi
  fi
  [ $alive = 0 ] && break
  sleep 1
done
wait $pid; rc=$?
if [ "$n" = 1 ]; then cat start.log
elif [ $rc != 0 ]; then grep -v '^20[0-9][0-9]-' start.log | tail -n 5; fi
grep '^{run}|' result.txt 2>/dev/null | sed 's/^/@@/'
exit $rc"""
        channel = self.root(command)
        result = None
        for line in channel.makefile("rb"):
            line = line.decode("utf-8", "replace").rstrip()
            if line.startswith("@@" + run + "|"):
                result = line.split("|", 2)[1:]
            else:
                log(line)
        code = channel.recv_exit_status()
        if code == -1 and not result:
            raise BackupError("disconnected", file=REMOTE_DIR + "/STATUS.txt")
        if code != 0 or not result or result[0] != "ok":
            raise BackupError("backup_failed")
        return result[1]

    def download(self, backup, parts, folder, progress):
        """Copy the backup as .tar. The file only gets its final name after it has been checked."""
        parent, name = backup.rsplit("/", 1)
        code, out, _ = self.root_text(f"du -sk {shlex.quote(backup)} | cut -f1")
        total = int(out.strip() or 0) * 1024 if code == 0 else 0
        os.makedirs(folder, exist_ok=True)
        if shutil.disk_usage(folder).free < total * 1.1 + (1 << 30):
            raise BackupError("pc_space")
        suffix = "" if set(parts) == set(PARTS) else "-partial"
        file = os.path.join(folder, f"paperless-{name}{suffix}.tar")
        partial = file + ".part"
        channel = self.root(f"tar -C {shlex.quote(parent)} -cf - {shlex.quote(name)}")
        threading.Thread(target=lambda: channel.makefile_stderr("rb").read(), daemon=True).start()
        received, last = 0, 0.0
        with open(partial, "wb") as f:
            while block := channel.recv(BLOCK):
                f.write(block)
                received += len(block)
                if time.monotonic() - last > 0.3:
                    last = time.monotonic()
                    progress(received, total)
        if channel.recv_exit_status() != 0:
            raise BackupError("copy_incomplete")
        count = check_tar(partial, name, parts)
        os.replace(partial, file)
        return file, count


def check_tar(file, name, parts):
    """Check that all selected parts are in the archive and compare every document with its checksum."""
    sums, found, listing = {}, set(), ""
    documents = f"{name}/media/documents/"
    try:
        with tarfile.open(file, "r:", encoding="utf-8", errors="surrogateescape") as tar:
            for m in tar:
                if m.name == f"{name}/data" and m.isdir():
                    found.add("data")
                if not m.isfile():
                    continue
                if m.name == f"{name}/file-list.txt":
                    listing = tar.extractfile(m).read().decode("utf-8", "surrogateescape")
                    found.add("documents")
                elif m.name == f"{name}/database.dump" and tar.extractfile(m).read(5) == b"PGDMP":
                    found.add("database")
                elif m.name == f"{name}/compose.yaml" and m.size:
                    found.add("config")
                elif m.name.startswith((documents + "originals/", documents + "archive/")):
                    md5, sha = hashlib.md5(), hashlib.sha256()
                    f = tar.extractfile(m)
                    while block := f.read(BLOCK):
                        md5.update(block)
                        sha.update(block)
                    sums[m.name[len(documents):]] = (md5.hexdigest(), sha.hexdigest())
    except (tarfile.TarError, OSError):
        raise BackupError("copy_damaged")
    if set(parts) - found:
        raise BackupError("copy_incomplete")
    count = 0
    for line in filter(None, listing.split("\n")):
        kind, checksum, path = line.split("|", 2)
        if not checksum or checksum not in sums.get(f"{kind}/{path}", ()):
            raise BackupError("copy_damaged")
        count += 1
    return count
