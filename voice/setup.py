import sys
import zipfile
from pathlib import Path

import httpx

from config import settings

MODEL_NAME = "vosk-model-small-en-us-0.15"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"


def download_model(target: Path | None = None, force: bool = False) -> Path:
    target = target or settings.vosk_model_dir
    if target.is_dir() and any(target.iterdir()) and not force:
        print(f"Model already present: {target}")
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    archive = target.parent / f"{MODEL_NAME}.zip"

    print(f"Downloading {MODEL_URL}")
    with httpx.stream(
        "GET",
        MODEL_URL,
        follow_redirects=True,
        timeout=120.0,
    ) as response:
        response.raise_for_status()
        with archive.open("wb") as handle:
            for chunk in response.iter_bytes():
                handle.write(chunk)

    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(target.parent)
    archive.unlink()

    if not target.is_dir():
        raise RuntimeError(f"Model was not extracted to {target}")

    print(f"Model ready: {target}")
    return target


if __name__ == "__main__":
    try:
        download_model()
    except Exception as exc:
        print(f"Download failed: {exc}")
        sys.exit(1)
