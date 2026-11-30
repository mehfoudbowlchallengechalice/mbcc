"""Build the deployment archive from an explicit list; never include local credentials."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "Dockerfile", ".dockerignore", ".gcloudignore", "README.md",
    "backend/__init__.py", "backend/server.py", "backend/sheets_adapter.py",
    "backend/groups.py", "backend/rate_limit.py", "backend/requirements.txt",
    "cloudrun/gunicorn.conf.py", "cloudrun/config_updates.py", "cloudrun/env.yaml",
    "cloudrun/update-live-source.sh", "cloudrun/deploy.sh", "cloudrun/setup_rate_limit_alert.py",
    "cloudrun/README.md", "cloudrun/START-HERE.txt", "cloudrun/package.py",
    "ios/MBCC/demo.json", "sheets/LiveScores.gs", "sheets/README.md",
)


if __name__ == "__main__":
    target = ROOT / "mbcc-cloudrun.zip"
    for name in FILES:
        if not (ROOT / name).is_file():
            raise SystemExit("Missing deployment file: " + name)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, name)
    print(f"Created {target.name} with {len(FILES)} files.")
