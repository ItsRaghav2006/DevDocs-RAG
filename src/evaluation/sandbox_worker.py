"""Trusted container entry point. The offline driver supplies this file with python -c."""
import asyncio
import importlib
import importlib.metadata
import io
import json
import os
import resource
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

OUTPUT_LIMIT = 8192


class OutputLimit(Exception):
    pass


class BoundedOutput(io.StringIO):
    def write(self, value):
        if self.tell()+len(value) > OUTPUT_LIMIT:
            raise OutputLimit
        return super().write(value)


def isolation():
    status = dict(line.rstrip().split(":\t", 1) for line in
                  Path("/proc/self/status").read_text().splitlines() if ":\t" in line)
    checks = {
        "non_root": os.getuid() == os.getgid() == 65534,
        "no_capabilities": all(int(status[key], 16) == 0 for key in ("CapEff", "CapPrm", "CapBnd")),
        "no_new_privileges": status["NoNewPrivs"] == "1",
        "seccomp": status["Seccomp"] == "2",
        "root_read_only": bool(os.statvfs("/").f_flag & os.ST_RDONLY),
        "loopback_only": set(os.listdir("/sys/class/net")) <= {"lo"},
        "memory_limited": int(Path("/sys/fs/cgroup/memory.max").read_text()) <= 256*1024*1024,
        "processes_limited": int(Path("/sys/fs/cgroup/pids.max").read_text()) <= 32,
        "cpu_limited": Path("/sys/fs/cgroup/cpu.max").read_text().split() == ["50000", "100000"],
        "no_socket": not os.path.exists("/var/run/docker.sock"),
        "environment_cleared": set(os.environ) <= {"LC_CTYPE"},
    }
    return checks


async def request(app, path):
    """Small in-process ASGI GET client. No network, external HTTP client or lifespan."""
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    await app({
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1", "method": "GET", "scheme": "http", "path": path,
        "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": [],
        "server": ("test", 80), "client": ("test", 12345),
    }, receive, send)
    return messages[0]["status"], json.loads(b"".join(
        message.get("body", b"") for message in messages if message["type"] == "http.response.body"
    ))


def execute(payload):
    for key, required in payload["requirements"].items():
        try:
            actual = (sys.version.split()[0] if key == "python"
                      else importlib.metadata.version(key))
        except importlib.metadata.PackageNotFoundError:
            return "dependency_unavailable", "required_package_missing"
        if actual != required:
            return "dependency_unavailable", "exact_version_mismatch"
    for name in payload["imports"]:
        importlib.import_module(name)
    namespace = {"__name__": "__main__"}
    out = BoundedOutput()
    with redirect_stdout(out), redirect_stderr(BoundedOutput()):
        exec(compile(payload["code"], "<snippet>", "exec"), namespace)
        if test := payload.get("endpoint"):
            status, body = asyncio.run(request(namespace[test["app"]], test["path"]))
            if status != test["status"] or body != test["json_body"]:
                return "failed", "endpoint_expectation_mismatch"
    expectation = payload.get("expected_stdout")
    if expectation is not None and out.getvalue() != expectation:
        return "failed", "stdout_expectation_mismatch"
    return "passed", "execution_and_supplied_checks_passed"


def main():
    try:
        checks = isolation()
    except (OSError, KeyError, ValueError):
        checks = {}
    if not checks or not all(checks.values()):
        print(json.dumps({"status": "unavailable", "reason": "isolation_probe_failed",
                          "isolation": checks}))
        return
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    except (ValueError, OSError):
        print(json.dumps({"status": "unavailable", "reason": "resource_limits_unavailable",
                          "isolation": checks}))
        return
    try:
        state, reason = execute(json.loads(sys.stdin.buffer.read(131073)))
    except (ImportError, ModuleNotFoundError):
        state, reason = "dependency_unavailable", "import_failed"
    except OutputLimit:
        state, reason = "failed", "output_limit"
    except MemoryError:
        state, reason = "failed", "memory_limit"
    except BaseException as error:
        state, reason = "failed", type(error).__name__
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(json.dumps({"status": state, "reason": reason, "isolation": checks,
                      "cpu_ms": (usage.ru_utime+usage.ru_stime)*1000,
                      "peak_rss_kib": usage.ru_maxrss}))


if __name__ == "__main__":
    main()
