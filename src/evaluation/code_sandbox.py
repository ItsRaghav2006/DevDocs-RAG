"""Local-only Docker driver for explicitly authorized offline snippet verification."""
import json
import os
import re
import subprocess
from pathlib import Path
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

from pydantic import Field, JsonValue

from src.generation.verification_schemas import VerificationModel

IMAGE = "devdocs_rag-api:latest"
OUTPUT_BYTES = 16_384


class EndpointCheck(VerificationModel):
    app: str = Field(default="app", pattern=r"^[A-Za-z][A-Za-z0-9_]*$")
    path: str = Field(pattern=r"^/[^?#]*$", max_length=500)
    status: int = Field(default=200, ge=100, le=599)
    json_body: JsonValue


def _docker(*args: str) -> str:
    result = subprocess.run(["docker", *args], check=True, capture_output=True,
                            text=True, encoding="utf-8", timeout=10)
    return result.stdout


def local_image(image: str) -> str:
    host = os.environ.get("DOCKER_HOST") or _docker(
        "context", "inspect", "--format", "{{.Endpoints.docker.Host}}").strip()
    if not host.startswith(("npipe://", "unix://")):
        raise ValueError("local socket Docker context required")
    info = json.loads(_docker("info", "--format", "{{json .}}"))
    if info.get("OSType") != "linux" or info.get("CgroupVersion") != "2":
        raise ValueError("Linux Docker with cgroup v2 is required")
    item, = json.loads(_docker("image", "inspect", image))
    identity = item["Id"]
    if (item["Config"].get("Volumes") or not re.fullmatch(r"sha256:[a-f0-9]{64}", identity)):
        raise ValueError("local image declares implicit mounts or lacks a stable ID")
    return identity


def _check_container(name: str, identity: str) -> None:
    item, = json.loads(_docker("inspect", "--type", "container", name))
    settings = item["HostConfig"]
    expected = {
        "NetworkMode": "none", "ReadonlyRootfs": True, "Privileged": False,
        "Memory": 256*1024**2, "MemorySwap": 256*1024**2, "NanoCpus": 500_000_000,
        "PidsLimit": 32, "IpcMode": "none", "CgroupnsMode": "private",
    }
    if (any(settings.get(k) != v for k, v in expected.items())
            or item["Config"]["User"] != "65534:65534" or item["Image"] != identity
            or item["Mounts"] or settings.get("CapAdd") or settings.get("Devices")
            or settings.get("DeviceRequests") or settings.get("PortBindings")
            or settings.get("PidMode") or settings.get("VolumesFrom")
            or settings["LogConfig"]["Type"] != "none"
            or not any(option in {"no-new-privileges", "no-new-privileges:true"}
                       for option in settings.get("SecurityOpt", []))
            or not any(cap.upper() == "ALL" for cap in settings.get("CapDrop", []))):
        raise ValueError("container isolation configuration mismatch")


def _attached(name: str, payload: bytes, timeout: float) -> dict:
    with subprocess.Popen(["docker", "start", "-ai", name], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
        output = bytearray()
        overflow = Event()

        def write() -> None:
            try:
                with process.stdin:
                    process.stdin.write(payload)
            except OSError:
                pass

        def read() -> None:
            while data := process.stdout.read1(4096):
                if len(output)+len(data) > OUTPUT_BYTES:
                    overflow.set()
                    return
                output.extend(data)

        writer = Thread(target=write, daemon=True)
        reader = Thread(target=read, daemon=True)
        writer.start()
        reader.start()
        deadline = monotonic()+timeout
        try:
            while process.poll() is None:
                remaining = deadline-monotonic()
                if remaining <= 0 or overflow.wait(min(.05, remaining)):
                    return ({"status": "failed", "reason": "output_limit"} if overflow.is_set()
                            else {"status": "timeout", "reason": "execution_deadline"})
            reader.join(max(0, deadline-monotonic()))
            if reader.is_alive() or overflow.is_set():
                return {"status": "failed", "reason": "output_limit_or_incomplete"}
            if process.returncode:
                state, = json.loads(_docker("inspect", "--format", "[{{json .State}}]", name))
                reason = "memory_limit" if state["OOMKilled"] else "container_process_failed"
                return {"status": "failed", "reason": reason}
            return json.loads(bytes(output))
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
            writer.join(1)
            reader.join(1)


class SandboxCleanupError(RuntimeError):
    pass


def run_sandbox(payload: dict, *, timeout: float, authorized: bool, image: str = IMAGE) -> dict:
    if not authorized:
        return {"status": "unavailable", "reason": "explicit_execution_authorization_required"}
    if not 0 < timeout <= 15:
        raise ValueError("sandbox timeout must be between 0 and 15 seconds")
    data = json.dumps(payload, ensure_ascii=True).encode()
    if len(data) > 131072:
        return {"status": "unsupported", "reason": "payload_limit"}
    worker = Path(__file__).with_name("sandbox_worker.py").read_text(encoding="utf-8")
    name = "devdocs-code-"+uuid4().hex
    created = False
    started = monotonic()
    try:
        identity = local_image(image)
        # Cleanup even if Docker creates the container before losing the response.
        created = True
        _docker("create", "--pull", "never", "-i", "--name", name, "--network", "none",
                "--user", "65534:65534", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--ipc", "none", "--cgroupns", "private",
                "--pids-limit", "32", "--cpus", "0.5", "--memory", "256m", "--memory-swap", "256m",
                "--log-driver", "none", "--no-healthcheck", "--workdir", "/",
                "--entrypoint", "/usr/bin/env", identity, "-i", "/usr/local/bin/python",
                "-I", "-B", "-c", worker)
        _check_container(name, identity)
        result = _attached(name, data, timeout)
        result["image_id"] = identity
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        result = {"status": "unavailable", "reason": "docker_or_isolation_unavailable"}
    finally:
        if created:
            try:
                subprocess.run(["docker", "rm", "-f", name], check=True, capture_output=True,
                               timeout=10)
            except subprocess.CalledProcessError as error:
                if b"No such container" not in error.stderr:
                    raise SandboxCleanupError(f"Could not confirm removal of {name}") from error
            except (OSError, subprocess.TimeoutExpired) as error:
                raise SandboxCleanupError(f"Could not confirm removal of {name}") from error
    result["wall_ms"] = (monotonic()-started)*1000
    return result
