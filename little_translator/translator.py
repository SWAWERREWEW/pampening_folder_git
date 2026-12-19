"""Offline English <-> Russian translator based on OPUS-MT models."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import ctranslate2
import sentencepiece as spm

ROOT = Path(__file__).resolve().parent
MODELS_DIR = ROOT / "models"

CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
LATIN_RE = re.compile(r"[A-Za-z]")
SENTENCE_RE = re.compile(
    r"\s*[^.!?…]+(?:[.!?…]+(?:[\"»”')\]]+)?)|\s*\S+$",
    re.UNICODE,
)

MAX_SOURCE_TOKENS = 450
BEAM_SIZE = 4


@dataclass(frozen=True)
class Direction:
    code: str
    source_lang: str
    target_lang: str
    model_dir: Path
    target_token: str | None = None


DIRECTIONS = {
    "en-ru": Direction(
        code="en-ru",
        source_lang="en",
        target_lang="ru",
        model_dir=MODELS_DIR / "en-ru",
        target_token=">>rus<<",
    ),
    "ru-en": Direction(
        code="ru-en",
        source_lang="ru",
        target_lang="en",
        model_dir=MODELS_DIR / "ru-en",
    ),
}


class ModelNotFoundError(FileNotFoundError):
    """Raised when converted OPUS-MT models are missing."""


def models_ready() -> bool:
    required = ("model.bin", "source.spm", "target.spm")
    return all(
        (direction.model_dir / name).exists()
        for direction in DIRECTIONS.values()
        for name in required
    )


def detect_direction(text: str) -> str:
    cyrillic = len(CYRILLIC_RE.findall(text))
    latin = len(LATIN_RE.findall(text))
    if cyrillic > latin:
        return "ru-en"
    return "en-ru"


def split_sentences(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped:
        return []
    parts = [part.strip() for part in SENTENCE_RE.findall(stripped) if part.strip()]
    return parts or [stripped]


class OpusTranslator:
    def __init__(self) -> None:
        if not models_ready():
            raise ModelNotFoundError(
                "Модели перевода не найдены. Сначала запустите setup.bat."
            )
        self._engines: dict[str, tuple[ctranslate2.Translator, spm.SentencePieceProcessor, spm.SentencePieceProcessor]] = {}

    def _load(self, direction: Direction):
        cached = self._engines.get(direction.code)
        if cached is not None:
            return cached

        engine = (
            ctranslate2.Translator(
                str(direction.model_dir),
                device="cpu",
                compute_type="int8",
                inter_threads=1,
                intra_threads=0,
            ),
            self._load_spm(direction.model_dir / "source.spm"),
            self._load_spm(direction.model_dir / "target.spm"),
        )
        self._engines[direction.code] = engine
        return engine

    @staticmethod
    def _load_spm(path: Path) -> spm.SentencePieceProcessor:
        processor = spm.SentencePieceProcessor()
        processor.load(str(path))
        return processor

    def translate(
        self,
        text: str,
        direction: str = "auto",
        progress_callback=None,
    ) -> tuple[str, str]:
        if not text.strip():
            return "", direction if direction != "auto" else "en-ru"

        resolved = detect_direction(text) if direction == "auto" else direction
        if resolved not in DIRECTIONS:
            raise ValueError(f"Неизвестное направление перевода: {direction}")

        model = DIRECTIONS[resolved]
        translator, source_spm, target_spm = self._load(model)

        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        jobs: list[tuple[int, str]] = []
        prepared_lines: list[list[str] | None] = []

        for line in lines:
            if not line.strip():
                prepared_lines.append(None)
                continue
            sentences = split_sentences(line)
            prepared_lines.append(sentences)
            for sentence in sentences:
                jobs.append((len(jobs), sentence))

        translated_sentences = [""] * len(jobs)
        total = len(jobs)

        for index, sentence in jobs:
            pieces = self._translate_sentence(
                sentence,
                model,
                translator,
                source_spm,
                target_spm,
            )
            translated_sentences[index] = pieces
            if progress_callback is not None:
                progress_callback(index + 1, total)

        cursor = 0
        output_lines: list[str] = []
        for prepared in prepared_lines:
            if prepared is None:
                output_lines.append("")
                continue
            chunk = translated_sentences[cursor : cursor + len(prepared)]
            cursor += len(prepared)
            output_lines.append(" ".join(part for part in chunk if part))

        return "\n".join(output_lines), resolved

    def _translate_sentence(
        self,
        sentence: str,
        model: Direction,
        translator: ctranslate2.Translator,
        source_spm: spm.SentencePieceProcessor,
        target_spm: spm.SentencePieceProcessor,
    ) -> str:
        chunks = self._split_long_sentence(sentence, source_spm, model.target_token)
        translated_chunks = [
            self._translate_tokens(
                self._encode(chunk, source_spm, model.target_token),
                translator,
                target_spm,
            )
            for chunk in chunks
        ]
        return " ".join(part for part in translated_chunks if part).strip()

    def _split_long_sentence(
        self,
        sentence: str,
        source_spm: spm.SentencePieceProcessor,
        target_token: str | None,
    ) -> list[str]:
        tokens = self._encode(sentence, source_spm, target_token)
        if len(tokens) <= MAX_SOURCE_TOKENS:
            return [sentence]

        words = sentence.split()
        if len(words) <= 1:
            return [sentence]

        chunks: list[str] = []
        current: list[str] = []
        for word in words:
            candidate = " ".join(current + [word])
            if current and len(self._encode(candidate, source_spm, target_token)) > MAX_SOURCE_TOKENS:
                chunks.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            chunks.append(" ".join(current))
        return chunks

    @staticmethod
    def _encode(
        text: str,
        source_spm: spm.SentencePieceProcessor,
        target_token: str | None,
    ) -> list[str]:
        tokens = source_spm.encode(text, out_type=str)
        if target_token:
            tokens = [target_token] + tokens
        tokens.append("</s>")
        return tokens

    @staticmethod
    def _translate_tokens(
        tokens: list[str],
        translator: ctranslate2.Translator,
        target_spm: spm.SentencePieceProcessor,
    ) -> str:
        results = translator.translate_batch(
            [tokens],
            beam_size=BEAM_SIZE,
            max_decoding_length=512,
        )
        hypothesis = results[0].hypotheses[0]
        cleaned = [
            token
            for token in hypothesis
            if token not in {"</s>", "<pad>", "<unk>"} and not token.startswith(">>")
        ]
        return target_spm.decode(cleaned).strip()
