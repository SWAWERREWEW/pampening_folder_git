from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date

from .forms import DiaryEntryForm
from .models import DiaryEntry


def entry_list(request):
    sort = request.GET.get("sort", "date_desc")
    search = request.GET.get("q", "").strip()
    date_from_raw = request.GET.get("date_from", "").strip()
    date_to_raw = request.GET.get("date_to", "").strip()
    date_from = parse_date(date_from_raw) if date_from_raw else None
    date_to = parse_date(date_to_raw) if date_to_raw else None

    entries = DiaryEntry.objects.all()

    if search:
        entries = entries.filter(Q(title__icontains=search) | Q(content__icontains=search))
    if date_from:
        entries = entries.filter(entry_date__gte=date_from)
    if date_to:
        entries = entries.filter(entry_date__lte=date_to)

    sort_map = {
        "date_desc": ["-entry_date", "-created_at"],
        "date_asc": ["entry_date", "created_at"],
        "title_asc": ["title", "-entry_date"],
        "title_desc": ["-title", "-entry_date"],
    }
    entries = entries.order_by(*sort_map.get(sort, sort_map["date_desc"]))

    paginator = Paginator(entries, 5)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "page_obj": page_obj,
        "sort": sort,
        "query": search,
        "date_from": date_from_raw,
        "date_to": date_to_raw,
    }
    return render(request, "diary/entry_list.html", context)


def entry_create(request):
    if request.method == "POST":
        form = DiaryEntryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("diary:entry_list")
    else:
        form = DiaryEntryForm()
    return render(request, "diary/entry_form.html", {"form": form, "form_title": "Новая запись"})


def entry_edit(request, pk: int):
    entry = get_object_or_404(DiaryEntry, pk=pk)
    if request.method == "POST":
        form = DiaryEntryForm(request.POST, instance=entry)
        if form.is_valid():
            form.save()
            return redirect("diary:entry_detail", pk=entry.pk)
    else:
        form = DiaryEntryForm(instance=entry)
    return render(request, "diary/entry_form.html", {"form": form, "form_title": "Редактировать запись"})


def entry_delete(request, pk: int):
    entry = get_object_or_404(DiaryEntry, pk=pk)
    if request.method == "POST":
        entry.delete()
        return redirect("diary:entry_list")
    return render(request, "diary/entry_confirm_delete.html", {"entry": entry})


def entry_detail(request, pk: int):
    entry = get_object_or_404(DiaryEntry, pk=pk)
    return render(request, "diary/entry_detail.html", {"entry": entry})
