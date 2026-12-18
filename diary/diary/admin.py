from django.contrib import admin

from .models import DiaryEntry


@admin.register(DiaryEntry)
class DiaryEntryAdmin(admin.ModelAdmin):
    list_display = ("entry_date", "title", "created_at")
    list_filter = ("entry_date",)
    search_fields = ("title", "content")

# Register your models here.
