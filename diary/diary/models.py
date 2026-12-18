from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class DiaryEntry(models.Model):
    title = models.CharField(max_length=200, verbose_name="Заголовок")
    content = models.TextField(verbose_name="Текст")
    entry_date = models.DateField(default=timezone.localdate, verbose_name="Дата записи")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-entry_date", "-created_at"]
        verbose_name = "Запись дневника"
        verbose_name_plural = "Записи дневника"

    def __str__(self) -> str:
        return f"{self.entry_date:%Y-%m-%d} | {self.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.export_to_file()

    def delete(self, *args, **kwargs):
        entry_path = self._entry_file_path()
        super().delete(*args, **kwargs)
        if entry_path.exists():
            entry_path.unlink()

    @staticmethod
    def _entries_dir() -> Path:
        entries_dir = Path(settings.BASE_DIR) / "diary_entries"
        entries_dir.mkdir(parents=True, exist_ok=True)
        return entries_dir

    def _entry_file_path(self) -> Path:
        safe_title = slugify(self.title, allow_unicode=True) or "bez-zagolovka"
        filename = f"{self.id}_{self.entry_date:%Y%m%d}_{safe_title}.txt"
        return self._entries_dir() / filename

    def export_to_file(self) -> None:
        entries_dir = self._entries_dir()
        old_pattern = f"{self.id}_*.txt"
        for old_file in entries_dir.glob(old_pattern):
            if old_file != self._entry_file_path():
                old_file.unlink()

        lines = [
            f"ID: {self.id}",
            f"Дата: {self.entry_date:%Y-%m-%d}",
            f"Заголовок: {self.title}",
            "",
            "Текст:",
            self.content,
            "",
            f"Создано: {self.created_at:%Y-%m-%d %H:%M:%S}",
            f"Обновлено: {self.updated_at:%Y-%m-%d %H:%M:%S}",
        ]
        self._entry_file_path().write_text("\n".join(lines) + "\n", encoding="utf-8")
