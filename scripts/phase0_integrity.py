"""Verify the immutable local Phase 0 inputs against the recorded SHA-256 manifest."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def sha256(path):
    dig = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            dig.update(chunk)
    return dig.hexdigest()


def main():
    manifest = json.loads((ROOT/"docs/phase0_source_manifest.json").read_text(encoding="utf-8"))
    result = {"verified": [], "missing": [], "mismatch": []}
    for item in manifest["files"]:
        path = ROOT / item["path"]
        if not path.exists():
            result["missing"].append(item["path"])
        elif sha256(path) != item["sha256"]:
            result["mismatch"].append(item["path"])
        else:
            result["verified"].append(item["path"])
    result["counts"] = {k: len(v) for k,v in result.items()}
    out = ROOT/"outputs/phase0_integrity.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(result["counts"])
    if result["missing"] or result["mismatch"]:
        raise SystemExit("Manifest validation failed")


if __name__ == "__main__":
    main()
