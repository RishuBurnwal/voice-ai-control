"""Pinned official Windows LiveKit server, project-local and checksum verified."""
import hashlib
from io import BytesIO
from pathlib import Path
import platform
import sys
import zipfile

import requests

VERSION = "1.13.10"
WINDOWS_SHA256 = {
    "amd64": "fd4b7c2c3c1e4c71adaa4f6a046ad1c0abaaaf1e09fae904b35bf231ffae11d2",
    "arm64": "887587684dae37cd21db8a16c1bae0647a48868bfaf49f6dc4e5972de4d850f1",
}


def server_binary(root: Path) -> Path:
    architecture = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "amd64"
    if sys.platform != "win32":
        raise RuntimeError("Configure hosted LIVEKIT_URL/key/secret or install LiveKit server for this platform")
    folder = root / ".runtime" / "livekit" / VERSION
    archive_path = folder / f"windows_{architecture}.zip"
    executable = folder / "livekit-server.exe"
    expected = WINDOWS_SHA256[architecture]
    if archive_path.exists():
        data = archive_path.read_bytes()
    else:
        url = f"https://github.com/livekit/livekit/releases/download/v{VERSION}/livekit_{VERSION}_windows_{architecture}.zip"
        with requests.get(url, stream=True, timeout=(5, 60)) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_content(1024 * 1024):
                data.extend(chunk)
                if len(data) > 100 * 1024 * 1024:
                    raise RuntimeError("LiveKit archive exceeds expected size")
        data = bytes(data)
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("LiveKit binary checksum mismatch; nothing executed")
    with zipfile.ZipFile(BytesIO(data)) as archive:
        payload = archive.read("livekit-server.exe")
    folder.mkdir(parents=True, exist_ok=True)
    archive_path.write_bytes(data)
    if not executable.exists() or hashlib.sha256(executable.read_bytes()).digest() != hashlib.sha256(payload).digest():
        executable.write_bytes(payload)
    return executable
