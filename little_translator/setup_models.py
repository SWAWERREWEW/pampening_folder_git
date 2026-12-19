"""Download OPUS-MT models and convert them to CTranslate2 for offline use."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "models" / "_raw"
OUT_DIR = ROOT / "models"

MODELS = (
    {
        "repo_id": "Helsinki-NLP/opus-mt-tc-big-en-zle",
        "raw_name": "opus-mt-tc-big-en-zle",
        "out_name": "en-ru",
    },
    {
        "repo_id": "Helsinki-NLP/opus-mt-tc-big-zle-en",
        "raw_name": "opus-mt-tc-big-zle-en",
        "out_name": "ru-en",
    },
)

ALLOW_PATTERNS = [
    "config.json",
    "generation_config.json",
    "pytorch_model.bin",
    "model.safetensors",
    "source.spm",
    "target.spm",
    "vocab.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
]

REQUIRED_OUTPUT = ("model.bin", "source.spm", "target.spm")


def converter_executable() -> Path:
    scripts_dir = Path(sys.executable).resolve().parent
    candidates = [
        scripts_dir / "ct2-transformers-converter.exe",
        scripts_dir / "ct2-transformers-converter",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "Не найден ct2-transformers-converter. Установите зависимости из requirements-setup.txt."
    )


def model_ready(path: Path) -> bool:
    return all((path / name).exists() for name in REQUIRED_OUTPUT)


def download_model(repo_id: str, destination: Path) -> None:
    from huggingface_hub import snapshot_download

    destination.mkdir(parents=True, exist_ok=True)
    print(f"Скачиваю {repo_id}...")
    snapshot_download(
        repo_id=repo_id,
        local_dir=str(destination),
        allow_patterns=ALLOW_PATTERNS,
    )


def convert_model(source_dir: Path, output_dir: Path) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)

    command = [
        str(converter_executable()),
        "--model",
        str(source_dir),
        "--output_dir",
        str(output_dir),
        "--quantization",
        "int8",
        "--copy_files",
        "source.spm",
        "target.spm",
        "--force",
    ]
    print(f"Конвертирую {source_dir.name} в CTranslate2...")
    subprocess.check_call(command)

    missing = [name for name in REQUIRED_OUTPUT if not (output_dir / name).exists()]
    if missing:
        raise RuntimeError(f"После конвертации не хватает файлов: {', '.join(missing)}")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    for item in MODELS:
        output_dir = OUT_DIR / item["out_name"]
        if model_ready(output_dir):
            print(f"Модель {item['out_name']} уже готова.")
            continue

        raw_dir = RAW_DIR / item["raw_name"]
        download_model(item["repo_id"], raw_dir)
        convert_model(raw_dir, output_dir)

    if RAW_DIR.exists():
        shutil.rmtree(RAW_DIR)

    print("Модели готовы. Можно запускать программу.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
