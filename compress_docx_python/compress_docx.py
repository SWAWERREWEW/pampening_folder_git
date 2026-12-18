#!/usr/bin/env python3
"""
Сжатие .docx до заданного размера с максимальным качеством изображений.

Алгоритм:
1. Извлекает все PNG/JPEG из документа
2. Бинарным поиском подбирает максимальный JPEG quality,
   при котором итоговый файл не превышает лимит
3. Сохраняет результат и резервную копию (.docx.bak)

Требования: Python 3.10+ и Pillow (pip install Pillow)
"""

from __future__ import annotations

import argparse
import io
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("Ошибка: установите Pillow командой: pip install Pillow", file=sys.stderr)
    sys.exit(1)


SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpeg", ".jpg", ".webp", ".bmp", ".tif", ".tiff"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Сжать .docx до заданного размера, сохранив максимальное качество картинок.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  python compress_docx.py document.docx
  python compress_docx.py document.docx --target-mb 7.8
  python compress_docx.py document.docx --target-mb 8 --output document_small.docx
  python compress_docx.py document.docx --min-quality 70 --max-quality 90
        """,
    )
    parser.add_argument("input", type=Path, help="Путь к исходному .docx")
    parser.add_argument(
        "--target-mb",
        type=float,
        default=7.8,
        help="Максимальный размер результата в МБ (по умолчанию: 7.8)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Куда сохранить результат (по умолчанию: перезаписать исходный файл)",
    )
    parser.add_argument(
        "--min-quality",
        type=int,
        default=50,
        help="Минимальный JPEG quality для поиска (по умолчанию: 50)",
    )
    parser.add_argument(
        "--max-quality",
        type=int,
        default=95,
        help="Максимальный JPEG quality для поиска (по умолчанию: 95)",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Не создавать резервную копию .docx.bak",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Только подобрать quality, не сохранять файл",
    )
    return parser.parse_args()


def validate_args(args: argparse.Namespace) -> None:
    if not args.input.exists():
        raise FileNotFoundError(f"Файл не найден: {args.input}")
    name_lower = args.input.name.lower()
    if not (name_lower.endswith(".docx") or ".docx." in name_lower):
        raise ValueError("Ожидается файл .docx")
    if args.target_mb <= 0:
        raise ValueError("--target-mb должен быть больше 0")
    if not (1 <= args.min_quality <= 100 and 1 <= args.max_quality <= 100):
        raise ValueError("quality должен быть в диапазоне 1..100")
    if args.min_quality > args.max_quality:
        raise ValueError("--min-quality не может быть больше --max-quality")


def list_media_files(work_dir: Path) -> list[Path]:
    media_dir = work_dir / "word" / "media"
    if not media_dir.exists():
        return []
    return sorted(
        p
        for p in media_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
    )


def image_to_jpeg_bytes(image: Image.Image, quality: int) -> bytes:
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        converted = image.convert("RGBA") if image.mode == "P" else image
        mask = converted.split()[-1] if converted.mode in ("RGBA", "LA") else None
        background.paste(converted, mask=mask)
        image = background
    elif image.mode != "RGB":
        image = image.convert("RGB")

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def extract_docx(docx_path: Path, dest_dir: Path) -> None:
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True)
    with zipfile.ZipFile(docx_path) as archive:
        archive.extractall(dest_dir)


def apply_jpeg_quality(work_dir: Path, quality: int) -> None:
    media_files = list_media_files(work_dir)
    for image_path in media_files:
        with Image.open(image_path) as image:
            jpeg_bytes = image_to_jpeg_bytes(image, quality)

        jpeg_path = image_path.with_suffix(".jpeg")
        jpeg_path.write_bytes(jpeg_bytes)
        if image_path != jpeg_path:
            image_path.unlink()


def update_docx_metadata_for_jpeg(work_dir: Path) -> None:
    rels_path = work_dir / "word" / "_rels" / "document.xml.rels"
    if rels_path.exists():
        text = rels_path.read_text(encoding="utf-8")
        for ext in (".png", ".jpg", ".webp", ".bmp", ".tif", ".tiff"):
            text = text.replace(f'{ext}"', '.jpeg"')
        rels_path.write_text(text, encoding="utf-8")

    content_types_path = work_dir / "[Content_Types].xml"
    if content_types_path.exists():
        text = content_types_path.read_text(encoding="utf-8")
        if 'Extension="jpeg"' not in text:
            text = text.replace(
                '<Default ContentType="image/png" Extension="png"/>',
                '<Default ContentType="image/png" Extension="png"/>'
                '<Default ContentType="image/jpeg" Extension="jpeg"/>',
            )
            content_types_path.write_text(text, encoding="utf-8")


def repackage_docx(work_dir: Path, output_path: Path) -> int:
    if output_path.exists():
        output_path.unlink()

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for file_path in sorted(work_dir.rglob("*")):
            if file_path.is_file():
                archive.write(file_path, file_path.relative_to(work_dir).as_posix())

    return output_path.stat().st_size


def build_compressed_docx(source_docx: Path, quality: int, temp_output: Path) -> int:
    with tempfile.TemporaryDirectory(prefix="compress_docx_") as temp_dir:
        work_dir = Path(temp_dir) / "work"
        extract_docx(source_docx, work_dir)

        media_files = list_media_files(work_dir)
        if not media_files:
            shutil.copy2(source_docx, temp_output)
            return temp_output.stat().st_size

        apply_jpeg_quality(work_dir, quality)
        update_docx_metadata_for_jpeg(work_dir)
        return repackage_docx(work_dir, temp_output)


def find_best_quality(
    source_docx: Path,
    target_bytes: int,
    min_quality: int,
    max_quality: int,
    verbose: bool = True,
) -> tuple[int, int]:
    best_quality = min_quality
    best_size = build_compressed_docx(source_docx, min_quality, source_docx.with_suffix(".tmp.docx"))
    temp_path = source_docx.with_suffix(".tmp.docx")
    temp_path.unlink(missing_ok=True)

    low = min_quality
    high = max_quality

    while low <= high:
        mid = (low + high) // 2
        temp_path = source_docx.with_suffix(".tmp.docx")
        size = build_compressed_docx(source_docx, mid, temp_path)
        temp_path.unlink(missing_ok=True)

        if verbose:
            print(f"  JPEG quality={mid:>2} -> {size / 1024 / 1024:.3f} MB")

        if size <= target_bytes:
            best_quality = mid
            best_size = size
            low = mid + 1
        else:
            high = mid - 1

    return best_quality, best_size


def main() -> int:
    args = parse_args()

    try:
        validate_args(args)
    except (FileNotFoundError, ValueError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1

    source = args.input.resolve()
    target_bytes = int(args.target_mb * 1024 * 1024)
    output = args.output.resolve() if args.output else source
    backup = source.with_suffix(".docx.bak")

    original_size = source.stat().st_size
    print(f"Исходный файл: {source.name}")
    print(f"Размер:        {original_size / 1024 / 1024:.2f} MB")
    print(f"Цель:          <= {args.target_mb:.2f} MB")
    print()
    print("Подбор максимального JPEG quality...")

    if original_size <= target_bytes:
        print("Файл уже меньше лимита, сжатие не требуется.")
        if args.output and args.output.resolve() != source:
            shutil.copy2(source, output)
            print(f"Копия сохранена: {output}")
        return 0

    best_quality, best_size = find_best_quality(
        source,
        target_bytes,
        args.min_quality,
        args.max_quality,
    )

    if best_size > target_bytes:
        print()
        print(
            f"Не удалось уложиться в {args.target_mb:.2f} MB "
            f"при quality >= {args.min_quality}.",
            file=sys.stderr,
        )
        print("Попробуйте уменьшить --min-quality или увеличить --target-mb.", file=sys.stderr)
        return 2

    print()
    print(f"Лучший результат: quality={best_quality}, размер={best_size / 1024 / 1024:.3f} MB")

    if args.dry_run:
        print("Dry-run: файл не сохранён.")
        return 0

    if not args.no_backup and not backup.exists() and output == source:
        shutil.copy2(source, backup)
        print(f"Резервная копия: {backup.name}")

    temp_output = source.with_suffix(".tmp.docx")
    build_compressed_docx(source, best_quality, temp_output)

    if output == source:
        temp_output.replace(source)
    else:
        shutil.move(temp_output, output)

    print(f"Готово: {output.name} ({output.stat().st_size / 1024 / 1024:.3f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
