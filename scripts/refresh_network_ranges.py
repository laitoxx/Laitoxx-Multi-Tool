import datetime
import hashlib
import ipaddress
import json
import tempfile
from pathlib import Path

from laitoxx.core.settings.network_manager import NetworkManager, new_session
from laitoxx.core.settings.paths import RESOURCES_DIR


def main():
    NetworkManager.apply()
    root = RESOURCES_DIR / "network"
    metadata = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(dir=root, prefix=".refresh-") as directory, new_session() as session:
        for name, source in metadata["files"].items():
            with session.get(source["url"], timeout=30, stream=True) as response:
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_content(65536):
                    content.extend(chunk)
                    if len(content) > 2_000_000:
                        raise ValueError("Allocation file exceeds 2 MB")
            networks = [ipaddress.ip_network(line) for line in content.decode().splitlines() if line and not line.startswith("#")]
            expected = 4 if "ipv4" in name else 6
            if not networks or any(network.version != expected for network in networks):
                raise ValueError("Unexpected network allocation data: " + name)
            (Path(directory) / name).write_bytes(content)
            source["sha256"] = hashlib.sha256(content).hexdigest()
        metadata["retrieved"] = datetime.datetime.now(datetime.UTC).date().isoformat()
        (Path(directory) / "sources.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        for name in (*metadata["files"], "sources.json"):
            (Path(directory) / name).replace(root / name)
    print("Updated RU/CN allocation snapshot; review the files and sources.json together")


if __name__ == "__main__":
    main()
