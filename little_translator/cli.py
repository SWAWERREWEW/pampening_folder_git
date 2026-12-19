"""Command-line interface for the offline translator."""

from __future__ import annotations

import argparse
import sys

from translator import ModelNotFoundError, OpusTranslator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Локальный переводчик английский <-> русский на моделях OPUS-MT."
    )
    parser.add_argument("text", nargs="?", help="Текст для перевода. Если не указан, читается stdin.")
    parser.add_argument(
        "--direction",
        choices=("auto", "en-ru", "ru-en"),
        default="auto",
        help="Направление перевода. По умолчанию определяется автоматически.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    text = args.text if args.text is not None else sys.stdin.read()

    try:
        translator = OpusTranslator()
        translated, direction = translator.translate(text, args.direction)
    except ModelNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.text is None:
        sys.stdout.write(translated)
        if translated and not translated.endswith("\n"):
            sys.stdout.write("\n")
    else:
        print(translated)
        print(f"[{direction}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
