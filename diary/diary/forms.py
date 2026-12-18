from django import forms

from .models import DiaryEntry


class DiaryEntryForm(forms.ModelForm):
    class Meta:
        model = DiaryEntry
        fields = ["entry_date", "title", "content"]
        widgets = {
            "entry_date": forms.DateInput(attrs={"type": "date"}),
            "title": forms.TextInput(attrs={"placeholder": "Короткий заголовок"}),
            "content": forms.Textarea(attrs={"rows": 8, "placeholder": "Опишите ваш день..."}),
        }
