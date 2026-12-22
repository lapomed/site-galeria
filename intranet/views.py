import calendar as _calmod
import json
from datetime import datetime, time, date as date_cls, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q
from django.forms import modelform_factory
from django.http import JsonResponse, Http404, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import (
    Event, EventProgramItem, Project, Collection, VirtualTour, Slide, Publication, TeamMember,
    NavItem, Artifact, TourCategory, LearningResource, Timeline, Partnership, AboutSection,
    ResearchArea, CoalitvsGroup, CoalitvsMember, SocialLink, ContactInfo, LcpPage,
    HomeVideoSection, HomeAboutBlock,
)
from django.utils.text import slugify

from .forms import EventForm, TaskForm, IntranetUserForm, NavItemForm, _StyledModelForm, BoardForm, ItemForm
from .models import (
    Task, Board, StatusLabel, Group, Item, Update, BoardColumn, ItemValue,
    DEFAULT_STATUS_LABELS, PRIORITY_CHOICES, DYNAMIC_COLUMN_KINDS, seed_board_columns,
    MuralPost, ContentCardConfig, DashboardLayout, QuickNote, UserLink, UserShortcut,
    Note,
)
from . import content_cards as cc
from . import dashboard_widgets as dw
from .columns import normalize_cell, CellError
from .permissions import (
    intranet_required, manager_required, menu_required, is_manager,
    is_intranet_user, can_edit_content,
)

# ---------------------------------------------------------------------------
# Registro de CRUD de conteúdo do site (genérico)
# role: "professor" (só professor) ou "intranet" (professor + colaborador)
# ---------------------------------------------------------------------------
# slug -> modelo editável pelo CRUD genérico de "Conteúdo do site".
# Eventos e Navegação (menu) têm telas dedicadas e ficam de fora daqui.
CONTENT_REGISTRY = {
    # Projetos e acervo
    "projetos":        {"model": Project,        "label": "Projetos",                 "icon": "🏛️"},
    "artefatos":       {"model": Artifact,       "label": "Artefatos (de projetos)",  "icon": "🏺"},
    "colecoes":        {"model": Collection,     "label": "Coleções Digitais",        "icon": "🗂️"},
    "visitas-3d":      {"model": VirtualTour,    "label": "Visitas 3D — Tours",       "icon": "🥽"},
    "categorias-3d":   {"model": TourCategory,   "label": "Visitas 3D — Categorias",  "icon": "🏷️"},
    # Home e aprendizado
    "slides":          {"model": Slide,          "label": "Slides da Home",           "icon": "🏠"},
    "video-home":      {"model": HomeVideoSection,"label": "Home — Seção de Vídeo",    "icon": "🎬"},
    "quem-somos-home": {"model": HomeAboutBlock,  "label": "Home — Seção Quem Somos",  "icon": "🏛️"},
    "hub":             {"model": LearningResource,"label": "Hub de Aprendizado",      "icon": "🎓"},
    "publicacoes":     {"model": Publication,    "label": "Publicações",              "icon": "📚"},
    "lcp":             {"model": LcpPage,        "label": "LCP — Página",             "icon": "🏺"},
    # Quem Somos
    "equipe":          {"model": TeamMember,     "label": "Equipe",                   "icon": "👥"},
    "secoes-sobre":    {"model": AboutSection,   "label": "Quem Somos — Seções",      "icon": "📄"},
    "linha-do-tempo":  {"model": Timeline,       "label": "Quem Somos — Linha do Tempo","icon": "🕰️"},
    "areas-pesquisa":  {"model": ResearchArea,   "label": "Quem Somos — Áreas de Pesquisa","icon": "🔬"},
    "parcerias":       {"model": Partnership,    "label": "Quem Somos — Parcerias",   "icon": "🤝"},
    # COALITVS
    "coalitvs-grupos": {"model": CoalitvsGroup,  "label": "COALITVS — Grupos",        "icon": "🌐"},
    "coalitvs-membros":{"model": CoalitvsMember, "label": "COALITVS — Pesquisadores", "icon": "🧑‍🔬"},
    # Rodapé / contato
    "redes":           {"model": SocialLink,     "label": "Redes Sociais",            "icon": "🔗"},
    "contato":         {"model": ContactInfo,    "label": "Contato — Informações",    "icon": "✉️"},
}


def _content_form_class(model):
    return modelform_factory(model, form=_StyledModelForm, exclude=["created_at", "updated_at"])


def _parse_date(value):
    """Lê ?date=YYYY-MM-DD (usado pelo atalho de criar a partir do calendário)."""
    if not value:
        return None
    try:
        return date_cls.fromisoformat(value[:10])
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Autenticação
# ---------------------------------------------------------------------------
def login_view(request):
    if request.user.is_authenticated and is_intranet_user(request.user):
        return redirect("intranet:dashboard")
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if not is_intranet_user(user):
            messages.error(request, "Sua conta não tem acesso à intranet. Fale com o administrador.")
        else:
            login(request, user)
            return redirect(request.GET.get("next") or "intranet:dashboard")
    return render(request, "intranet/login.html", {"form": form})


def logout_view(request):
    logout(request)
    return redirect("intranet:login")


# ---------------------------------------------------------------------------
# Painel
# ---------------------------------------------------------------------------
def _done_item_q():
    """Q que casa itens cujo (board, status_key) é um StatusLabel 'is_done'."""
    q = Q()
    for board_id, key in StatusLabel.objects.filter(is_done=True).values_list("board_id", "key"):
        q |= Q(board_id=board_id, status_key=key)
    return q


def _dashboard_known_keys(user):
    """Chaves de widget que ESTE usuário pode ver (core + conteúdo permitido)."""
    content_slugs = [s for s in CONTENT_REGISTRY if can_edit_content(user, s)]
    content_keys = [f"content:{s}" for s in content_slugs]
    all_keys = list(dw.CORE_WIDGETS.keys()) + content_keys
    return all_keys, set(all_keys)


def _month_calendar(now):
    """Grade do mês atual + dias que têm evento, para o widget Calendário."""
    today = now.date()
    weeks = _calmod.Calendar(firstweekday=6).monthdayscalendar(today.year, today.month)
    event_days = sorted({
        e.start_at.day for e in
        Event.objects.filter(start_at__year=today.year, start_at__month=today.month)
    })
    meses = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
             "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
    return {
        "cal_weeks": weeks,
        "cal_event_days": event_days,
        "cal_today_day": today.day,
        "cal_month_label": f"{meses[today.month - 1]} de {today.year}",
        "cal_weekday_labels": ["D", "S", "T", "Q", "Q", "S", "S"],
    }


@intranet_required
def dashboard(request):
    now = timezone.now()
    done_q = _done_item_q()
    open_items = Item.objects.exclude(done_q)  # exclude(Q()) não exclui nada => todos
    done_count = Item.objects.filter(done_q).count() if done_q else 0
    my_tasks = (open_items.filter(assignees=request.user)
                .order_by("due_date", "-created_at")[:8])
    # Próximos prazos: só das tarefas DO usuário (perfil de cada um).
    upcoming_deadlines = (open_items.filter(assignees=request.user, due_date__gte=now.date())
                          .order_by("due_date")[:6])
    upcoming_events = Event.objects.filter(start_at__gte=now).order_by("start_at")[:5]
    counts = {
        "abertos": open_items.count(),
        "concluidos": done_count,
        "quadros": Board.objects.filter(archived=False).count(),
        "eventos": Event.objects.count(),
    }
    mural_posts = MuralPost.objects.select_related("author")[:50]

    # --- Dados dos widgets novos -------------------------------------------
    project_items = open_items.select_related("board").order_by("-created_at")[:8]
    team_members = TeamMember.objects.filter(active=True).order_by("order")[:12]
    team_count = TeamMember.objects.filter(active=True).count()
    try:
        from repositorio.models import RepoFile
        repo_recent = list(RepoFile.objects.filter(status="ready").order_by("-created_at")[:4])
        repo_count = RepoFile.objects.filter(status="ready").count()
        recent_media = [f for f in RepoFile.objects.filter(status="ready").order_by("-created_at")[:40]
                        if f.kind() == "image"][:8]
    except Exception:
        repo_recent, repo_count, recent_media = [], 0, []
    quicknote = QuickNote.objects.filter(user=request.user).first()
    user_links = list(UserLink.objects.filter(user=request.user))
    can_edit_equipe = can_edit_content(request.user, "equipe")
    # App Notes: notas recentes (tile) + notas marcadas p/ Notas rápidas
    notes_active = Note.objects.filter(user=request.user, trashed_at__isnull=True)
    notes_recent = list(notes_active[:4])
    quick_pinned = list(notes_active.filter(show_in_quick=True)[:6])

    # --- Montagem dos widgets (ordem por usuário) --------------------------
    configs = {c.slug: c for c in ContentCardConfig.objects.all()}
    all_keys, known = _dashboard_known_keys(request.user)
    layout = DashboardLayout.objects.filter(user=request.user).first()
    order = dw.sanitize_order(layout.order if layout else dw.DEFAULT_ORDER, known)
    overrides = (layout.settings or {}) if layout else {}
    available_keys = [k for k in all_keys if k not in order]

    def _apply_span_color(d, size, base_color, base_icon, ov):
        """Aplica override (cols/rows/color/icon) por usuário sobre os defaults."""
        bc, br = dw.default_span(size)
        d["cols"] = dw.clamp_cols(ov.get("cols"), bc)
        d["rows"] = dw.clamp_rows(ov.get("rows"), br)
        d["color"] = cc.clean_color(ov.get("color")) or base_color
        d["icon"] = cc.clean_icon(ov.get("icon")) or base_icon
        return d

    def descriptor(key):
        ov = overrides.get(key) or {}
        if key.startswith("content:"):
            slug = key.split(":", 1)[1]
            dft = cc.default_for(slug)
            cfg = configs.get(slug)
            reg = CONTENT_REGISTRY[slug]
            d = {
                "key": key, "size": "sm",
                "partial": "intranet/dashboard/w_content.html",
                "title": (cfg.label if cfg and cfg.label else reg["label"]),
                "count": reg["model"].objects.count(),
                "url": reverse("intranet:content_list", args=[slug]),
            }
            base_color = cfg.color if cfg and cfg.color else dft["color"]
            base_icon = cfg.icon if cfg and cfg.icon else dft["icon"]
            return _apply_span_color(d, "sm", base_color, base_icon, ov)
        meta = dw.CORE_WIDGETS[key]
        d = {
            "key": key, "title": meta["title"], "size": meta["size"],
            "partial": f"intranet/dashboard/w_{key}.html",
        }
        return _apply_span_color(d, meta["size"], "#0A84FF", meta["icon"], ov)

    enabled = [descriptor(k) for k in order]
    available = [descriptor(k) for k in available_keys]

    # Atalhos do usuário (semeia os padrões se o widget está ligado e ainda vazio)
    if "atalhos" in order:
        _ensure_user_shortcuts(request.user)
    user_shortcuts = _resolved_shortcuts(request.user)

    ctx = {
        "my_tasks": my_tasks, "upcoming_deadlines": upcoming_deadlines,
        "upcoming_events": upcoming_events, "counts": counts,
        "mural_posts": mural_posts, "nav": "dashboard",
        "project_items": project_items, "team_members": team_members,
        "team_count": team_count, "repo_recent": repo_recent, "repo_count": repo_count,
        "recent_media": recent_media, "quicknote": quicknote, "user_links": user_links,
        "notes_recent": notes_recent, "quick_pinned": quick_pinned,
        "enabled": enabled, "available": available,
        "user_shortcuts": user_shortcuts, "can_edit_equipe": can_edit_equipe,
        "shortcut_targets": dw.SHORTCUT_TARGETS,
        "widget_colors": cc.COLOR_PALETTE, "widget_icons": cc.ICON_CHOICES,
    }
    ctx.update(_month_calendar(now))
    return render(request, "intranet/dashboard.html", ctx)


# --- Atalhos do painel (widget "Atalhos", por usuário) ---------------------
def _ensure_user_shortcuts(user):
    """Semeia os atalhos padrão a 1ª vez que o usuário precisa editá-los."""
    qs = UserShortcut.objects.filter(user=user)
    if not qs.exists():
        for i, key in enumerate(dw.DEFAULT_SHORTCUTS):
            t = dw.SHORTCUT_TARGETS[key]
            UserShortcut.objects.create(
                user=user, label=t["label"], icon=t["icon"], color=t["color"],
                target=key, order=i,
            )
    return UserShortcut.objects.filter(user=user)


def _shortcut_href(sc):
    if sc.target and sc.target in dw.SHORTCUT_TARGETS:
        try:
            return reverse(dw.SHORTCUT_TARGETS[sc.target]["url"])
        except Exception:
            return "#"
    return sc.external_url or "#"


def _resolved_shortcuts(user):
    """Lista pronta p/ template. Usa as linhas do usuário; se vazio, os padrões."""
    rows = list(UserShortcut.objects.filter(user=user))
    if rows:
        return [{"pk": s.pk, "label": s.label, "icon": s.icon, "color": s.color,
                 "href": _shortcut_href(s)} for s in rows]
    return [{"pk": None, "label": dw.SHORTCUT_TARGETS[k]["label"],
             "icon": dw.SHORTCUT_TARGETS[k]["icon"], "color": dw.SHORTCUT_TARGETS[k]["color"],
             "href": reverse(dw.SHORTCUT_TARGETS[k]["url"])} for k in dw.DEFAULT_SHORTCUTS]


@intranet_required
@require_POST
def dashboard_layout_save(request):
    """Salva a ordem/seleção de widgets do painel do usuário (JSON {order:[...]})."""
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, TypeError):
        data = {}
    _all, known = _dashboard_known_keys(request.user)
    clean = dw.sanitize_order(data.get("order") or [], known)
    DashboardLayout.objects.update_or_create(user=request.user, defaults={"order": clean})
    return JsonResponse({"ok": True, "order": clean})


@intranet_required
@require_POST
def quicknote_save(request):
    """Salva o bloco de notas rápidas do usuário."""
    QuickNote.objects.update_or_create(
        user=request.user, defaults={"body": (request.POST.get("body") or "")[:5000]},
    )
    messages.success(request, "Nota salva.")
    return redirect("intranet:dashboard")


@intranet_required
@require_POST
def userlink_add(request):
    """Adiciona um link útil ao painel do usuário."""
    label = (request.POST.get("label") or "").strip()[:120]
    url = (request.POST.get("url") or "").strip()[:500]
    if label and url:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        nxt = (UserLink.objects.filter(user=request.user).count())
        UserLink.objects.create(user=request.user, label=label, url=url, order=nxt)
    return redirect("intranet:dashboard")


@intranet_required
@require_POST
def userlink_delete(request, pk):
    get_object_or_404(UserLink, pk=pk, user=request.user).delete()
    return redirect("intranet:dashboard")


# --- App Notes (estilo Apple Notes), por usuário ---------------------------
def _note_json(n):
    return {
        "id": n.pk, "title": n.title, "body": n.body,
        "pinned": n.pinned, "quick": n.show_in_quick,
        "trashed": n.trashed_at is not None,
        "updated": timezone.localtime(n.updated_at).strftime("%d/%m/%Y %H:%M"),
    }


@intranet_required
def notes_data(request):
    """Lista as notas do usuário (ativas + lixeira), em JSON."""
    rows = Note.objects.filter(user=request.user)
    return JsonResponse({"notes": [_note_json(n) for n in rows]})


@intranet_required
@require_POST
def note_create(request):
    """Cria uma nota vazia e devolve seus dados."""
    n = Note.objects.create(user=request.user)
    return JsonResponse(_note_json(n))


@intranet_required
@require_POST
def note_save(request, pk):
    """Autosave de título/corpo de uma nota do usuário."""
    n = get_object_or_404(Note, pk=pk, user=request.user)
    n.title = (request.POST.get("title") or "")[:200]
    n.body = (request.POST.get("body") or "")[:20000]
    n.save(update_fields=["title", "body", "updated_at"])
    return JsonResponse(_note_json(n))


@intranet_required
@require_POST
def note_flag(request, pk):
    """Alterna 'fixada' (pinned) e/ou 'exibir em Notas rápidas' (quick)."""
    n = get_object_or_404(Note, pk=pk, user=request.user)
    fields = []
    if "pinned" in request.POST:
        n.pinned = request.POST.get("pinned") in ("1", "true", "on")
        fields.append("pinned")
    if "quick" in request.POST:
        n.show_in_quick = request.POST.get("quick") in ("1", "true", "on")
        fields.append("show_in_quick")
    if fields:
        n.save(update_fields=fields + ["updated_at"])
    return JsonResponse(_note_json(n))


@intranet_required
@require_POST
def note_trash(request, pk):
    n = get_object_or_404(Note, pk=pk, user=request.user)
    n.trashed_at = timezone.now()
    n.save(update_fields=["trashed_at", "updated_at"])
    return JsonResponse(_note_json(n))


@intranet_required
@require_POST
def note_restore(request, pk):
    n = get_object_or_404(Note, pk=pk, user=request.user)
    n.trashed_at = None
    n.save(update_fields=["trashed_at", "updated_at"])
    return JsonResponse(_note_json(n))


@intranet_required
@require_POST
def note_delete(request, pk):
    """Exclui a nota definitivamente (só o dono)."""
    get_object_or_404(Note, pk=pk, user=request.user).delete()
    return JsonResponse({"ok": True})


@intranet_required
@require_POST
def dashboard_widget_save(request):
    """Salva override (cols/rows/color/icon) de um widget do painel (JSON)."""
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, TypeError):
        data = {}
    key = data.get("key") or ""
    _all, known = _dashboard_known_keys(request.user)
    if key not in known:
        return JsonResponse({"ok": False, "error": "widget desconhecido"}, status=400)
    entry = {}
    if "cols" in data:
        entry["cols"] = dw.clamp_cols(data.get("cols"), 1)
    if "rows" in data:
        entry["rows"] = dw.clamp_rows(data.get("rows"), 1)
    if data.get("color"):
        c = cc.clean_color(data.get("color"))
        if c:
            entry["color"] = c
    if data.get("icon"):
        ic = cc.clean_icon(data.get("icon"))
        if ic:
            entry["icon"] = ic
    layout, _ = DashboardLayout.objects.get_or_create(user=request.user)
    s = dict(layout.settings or {})
    s[key] = {**(s.get(key) or {}), **entry}
    layout.settings = s
    layout.save(update_fields=["settings", "updated_at"])
    return JsonResponse({"ok": True, "settings": s[key]})


@intranet_required
@require_POST
def shortcut_add(request):
    """Adiciona um atalho (interno via target do catálogo, ou externo via URL)."""
    _ensure_user_shortcuts(request.user)
    target = (request.POST.get("target") or "").strip()
    label = (request.POST.get("label") or "").strip()[:80]
    nxt = UserShortcut.objects.filter(user=request.user).count()
    if target in dw.SHORTCUT_TARGETS:
        t = dw.SHORTCUT_TARGETS[target]
        UserShortcut.objects.create(
            user=request.user, label=label or t["label"], icon=t["icon"],
            color=cc.clean_color(request.POST.get("color")) or t["color"],
            target=target, order=nxt,
        )
    else:
        url = (request.POST.get("external_url") or "").strip()[:500]
        if label and url:
            if not url.startswith(("http://", "https://")):
                url = "https://" + url
            UserShortcut.objects.create(
                user=request.user, label=label,
                icon=cc.clean_icon(request.POST.get("icon")) or "fa-solid fa-link",
                color=cc.clean_color(request.POST.get("color")) or "#0A84FF",
                external_url=url, order=nxt,
            )
    return redirect("intranet:dashboard")


@intranet_required
@require_POST
def shortcut_save(request, pk):
    """Edita rótulo/cor/ícone de um atalho do usuário."""
    sc = get_object_or_404(UserShortcut, pk=pk, user=request.user)
    label = (request.POST.get("label") or "").strip()[:80]
    if label:
        sc.label = label
    c = cc.clean_color(request.POST.get("color"))
    if c:
        sc.color = c
    ic = cc.clean_icon(request.POST.get("icon"))
    if ic:
        sc.icon = ic
    sc.save()
    return redirect("intranet:dashboard")


@intranet_required
@require_POST
def shortcut_delete(request, pk):
    get_object_or_404(UserShortcut, pk=pk, user=request.user).delete()
    return redirect("intranet:dashboard")


@intranet_required
@require_POST
def shortcut_reorder(request):
    """Reordena os atalhos do usuário (JSON {order:[pk,...]})."""
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, TypeError):
        data = {}
    ids = data.get("order") or []
    owned = {s.pk: s for s in UserShortcut.objects.filter(user=request.user)}
    i = 0
    for pk in ids:
        s = owned.get(pk)
        if s:
            s.order = i
            s.save(update_fields=["order"])
            i += 1
    return JsonResponse({"ok": True})


@intranet_required
@require_POST
def mural_post(request):
    """Publica um recado no mural coletivo."""
    body = (request.POST.get("body") or "").strip()
    if body:
        MuralPost.objects.create(author=request.user, body=body)
        messages.success(request, "Recado publicado no mural.")
    return redirect("intranet:dashboard")


@intranet_required
@require_POST
def mural_delete(request, pk):
    """Apaga um recado — permitido ao autor ou a um gestor."""
    post = get_object_or_404(MuralPost, pk=pk)
    if not (is_manager(request.user) or post.author_id == request.user.id):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    post.delete()
    messages.success(request, "Recado removido.")
    return redirect("intranet:dashboard")


# ---------------------------------------------------------------------------
# Eventos (intranet)
# ---------------------------------------------------------------------------
@menu_required("eventos")
def events_list(request):
    events = Event.objects.all()
    return render(request, "intranet/events/list.html", {"events": events, "nav": "eventos"})


@menu_required("eventos")
def event_form(request, pk=None):
    instance = get_object_or_404(Event, pk=pk) if pk else None
    initial = None
    if instance is None:
        d = _parse_date(request.GET.get("date"))
        if d:
            initial = {"start_at": datetime.combine(d, time(9, 0))}
    form = EventForm(request.POST or None, request.FILES or None,
                     instance=instance, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if not obj.created_by_id:
            obj.created_by = request.user
        obj.save()
        _save_program(request, obj)
        messages.success(request, "Evento salvo com sucesso.")
        return redirect("intranet:events_list")
    return render(request, "intranet/events/form.html", {
        "form": form, "instance": instance, "nav": "eventos",
        "registrations": instance.registrations.all() if instance else None,
    })


@menu_required("eventos")
def event_registrations_csv(request, pk):
    import csv
    event = get_object_or_404(Event, pk=pk)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="inscritos-{event.slug}.csv"'
    resp.write("﻿")  # BOM p/ o Excel abrir os acentos corretamente
    w = csv.writer(resp)
    w.writerow(["Nome", "E-mail", "Documento", "Numero", "Instituicao", "Data"])
    for r in event.registrations.all():
        w.writerow([r.name, r.email, r.get_document_type_display() if r.document_type else "",
                    r.document_number, r.institution,
                    r.created_at.strftime("%d/%m/%Y %H:%M")])
    return resp


def _save_program(request, event):
    """Recria o programa do evento a partir das linhas dinâmicas do form."""
    times = request.POST.getlist("prog_time")
    speakers = request.POST.getlist("prog_speakers")
    titles = request.POST.getlist("prog_title")
    event.program_items.all().delete()
    order = 0
    for t, s, ti in zip(times, speakers, titles):
        if t.strip() or s.strip() or ti.strip():
            EventProgramItem.objects.create(
                event=event, time_label=t.strip()[:60],
                speakers=s.strip(), title=ti.strip(), order=order)
            order += 1


@menu_required("eventos")
@require_POST
def event_delete(request, pk):
    get_object_or_404(Event, pk=pk).delete()
    messages.success(request, "Evento excluído.")
    return redirect("intranet:events_list")


# ---------------------------------------------------------------------------
# Tarefas (Kanban)
# ---------------------------------------------------------------------------
@menu_required("tarefas")
def tasks_board(request):
    columns = []
    for key, label in Task.STATUS_CHOICES:
        columns.append({
            "key": key, "label": label,
            "tasks": Task.objects.filter(status=key).prefetch_related("assignees").order_by("order", "-created_at"),
        })
    return render(request, "intranet/tasks/board.html", {"columns": columns, "nav": "tarefas"})


@menu_required("tarefas")
def task_form(request, pk=None):
    instance = get_object_or_404(Task, pk=pk) if pk else None
    initial = None
    if instance is None:
        d = _parse_date(request.GET.get("date"))
        if d:
            initial = {"due_date": d}
    form = TaskForm(request.POST or None, instance=instance, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if not obj.created_by_id:
            obj.created_by = request.user
        obj.save()
        form.save_m2m()
        messages.success(request, "Tarefa salva.")
        return redirect("intranet:tasks_board")
    return render(request, "intranet/tasks/form.html",
                  {"form": form, "instance": instance, "nav": "tarefas"})


@menu_required("tarefas")
@require_POST
def task_delete(request, pk):
    get_object_or_404(Task, pk=pk).delete()
    messages.success(request, "Tarefa excluída.")
    return redirect("intranet:tasks_board")


@menu_required("tarefas")
@require_POST
def task_move(request):
    """Recebe JSON {task_id, status, ordered_ids:[...]} e reordena a coluna destino."""
    try:
        data = json.loads(request.body or "{}")
        task_id = int(data["task_id"])
        status = data["status"]
        ordered_ids = [int(i) for i in data.get("ordered_ids", [])]
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"ok": False, "error": "payload inválido"}, status=400)
    if status not in dict(Task.STATUS_CHOICES):
        return JsonResponse({"ok": False, "error": "status inválido"}, status=400)
    with transaction.atomic():
        Task.objects.filter(pk=task_id).update(status=status)
        for i, tid in enumerate(ordered_ids):
            Task.objects.filter(pk=tid).update(order=i)
    return JsonResponse({"ok": True})


# ---------------------------------------------------------------------------
# Quadros (gerenciador estilo Monday)
# ---------------------------------------------------------------------------
def _board_with_data(slug):
    return get_object_or_404(
        Board.objects.prefetch_related(
            "status_labels", "columns", "groups__items__assignees",
        ),
        slug=slug,
    )


def _active_users_map():
    return {u.pk: (u.get_full_name() or u.username)
            for u in User.objects.filter(is_active=True)}


def _attach_cells(items, columns, values_by_item, status_map):
    """Anexa a cada item: status_label e row_cells = [(coluna, valor_dinâmico_ou_None)]."""
    for item in items:
        item.status_label = status_map.get(item.status_key)
        item.assignee_ids = {a.pk for a in item.assignees.all()}
        vmap = values_by_item.get(item.pk, {})
        item.row_cells = [(c, vmap.get(c.pk)) for c in columns]


@menu_required("tarefas")
def boards_list(request):
    boards = (Board.objects.filter(archived=False)
              .annotate(item_count=Count("items"))
              .order_by("order", "name"))
    return render(request, "intranet/boards/list.html", {"boards": boards, "nav": "tarefas"})


@menu_required("tarefas")
def board_create(request):
    form = BoardForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        board = form.save(commit=False)
        board.created_by = request.user
        board.save()
        for i, spec in enumerate(DEFAULT_STATUS_LABELS):
            StatusLabel.objects.create(board=board, order=i, **spec)
        Group.objects.create(board=board, name="Geral", order=0)
        seed_board_columns(board)
        messages.success(request, "Quadro criado.")
        return redirect("intranet:board_detail", slug=board.slug)
    return render(request, "intranet/boards/form.html",
                  {"form": form, "instance": None, "nav": "tarefas"})


@menu_required("tarefas")
def board_edit(request, slug):
    board = get_object_or_404(Board, slug=slug)
    form = BoardForm(request.POST or None, instance=board)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Quadro atualizado.")
        return redirect("intranet:board_detail", slug=board.slug)
    return render(request, "intranet/boards/form.html",
                  {"form": form, "instance": board, "nav": "tarefas"})


@menu_required("tarefas")
def board_detail(request, slug):
    board = _board_with_data(slug)
    # auto-seed defensivo: quadros antigos que não passaram pela migração/criação
    if not board.columns.all():
        seed_board_columns(board)
        board = _board_with_data(slug)
    columns = [c for c in board.columns.all() if c.active]
    status_map = {s.key: s for s in board.status_labels.all()}
    dyn_ids = [c.pk for c in columns if not c.is_system]
    values_by_item = {}
    if dyn_ids:
        for iv in ItemValue.objects.filter(column_id__in=dyn_ids, item__board=board):
            values_by_item.setdefault(iv.item_id, {})[iv.column_id] = iv.value
    for group in board.groups.all():
        _attach_cells(group.items.all(), columns, values_by_item, status_map)
    return render(request, "intranet/boards/detail.html", {
        "board": board, "columns": columns,
        "status_labels": board.status_labels.all(),
        "priority_choices": PRIORITY_CHOICES,
        "users_map": _active_users_map(),
        "nav": "tarefas", "view": "tabela",
    })


ITEM_CELL_FIELDS = {"name", "status_key", "due_date", "priority", "description",
                    "assignees", "assignee_toggle"}


def _render_item_cell(request, item, field):
    item.status_label = {s.key: s for s in item.board.status_labels.all()}.get(item.status_key)
    item.assignee_ids = set(item.assignees.values_list("pk", flat=True))
    return render(request, "intranet/boards/_cell.html", {
        "item": item, "field": field, "status_labels": item.board.status_labels.all(),
        "priority_choices": PRIORITY_CHOICES,
        "users_map": _active_users_map(),
    })


@menu_required("tarefas")
@require_POST
def item_create(request):
    board = get_object_or_404(Board, pk=request.POST.get("board"))
    group = get_object_or_404(Group, pk=request.POST.get("group"), board=board)
    name = (request.POST.get("name") or "").strip()
    if not name:
        return HttpResponse("nome obrigatório", status=400)
    first_label = board.status_labels.first()
    item = Item.objects.create(
        board=board, group=group, name=name,
        status_key=first_label.key if first_label else "",
        created_by=request.user,
    )
    item.status_label = first_label
    item.assignee_ids = set()
    columns = [c for c in board.columns.all() if c.active]
    item.row_cells = [(c, None) for c in columns]
    if request.headers.get("HX-Request"):
        return render(request, "intranet/boards/_row.html", {
            "item": item, "board": board, "columns": columns,
            "status_labels": board.status_labels.all(), "priority_choices": PRIORITY_CHOICES,
            "users_map": _active_users_map(),
        })
    messages.success(request, "Item criado.")
    return redirect("intranet:board_detail", slug=board.slug)


@menu_required("tarefas")
def item_edit(request, pk):
    item = get_object_or_404(Item, pk=pk)
    form = ItemForm(request.POST or None, instance=item, board=item.board)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Item salvo.")
        return redirect("intranet:board_detail", slug=item.board.slug)
    return render(request, "intranet/boards/item_form.html",
                  {"form": form, "item": item, "nav": "tarefas"})


@menu_required("tarefas")
@require_POST
def item_delete(request, pk):
    item = get_object_or_404(Item, pk=pk)
    slug = item.board.slug
    item.delete()
    messages.success(request, "Item excluído.")
    return redirect("intranet:board_detail", slug=slug)


def _render_dynamic_cell(request, item, column, value=None):
    if value is None:
        iv = ItemValue.objects.filter(item=item, column=column).first()
        value = iv.value if iv else {}
    return render(request, "intranet/boards/_cell_dynamic.html", {
        "item": item, "column": column, "value": value,
        "users_map": _active_users_map(),
    })


def _dynamic_cell_update(request, item, field):
    try:
        col_id = int(field.split(":", 1)[1])
    except (ValueError, IndexError):
        return HttpResponse("coluna inválida", status=400)
    column = get_object_or_404(BoardColumn, pk=col_id, board=item.board)
    if column.is_system:
        return HttpResponse("coluna de sistema usa o campo nativo", status=400)
    try:
        value = normalize_cell(column, request)
    except CellError as e:
        return HttpResponse(str(e), status=400)
    ItemValue.objects.update_or_create(item=item, column=column, defaults={"value": value})
    return _render_dynamic_cell(request, item, column, value)


@menu_required("tarefas")
@require_POST
def item_cell_update(request, pk):
    item = get_object_or_404(Item, pk=pk)
    field = request.POST.get("field", "")
    if field.startswith("col:"):
        return _dynamic_cell_update(request, item, field)
    if field not in ITEM_CELL_FIELDS:
        return HttpResponse("campo inválido", status=400)
    value = request.POST.get("value", "")
    if field == "assignees":
        ids = [int(i) for i in request.POST.getlist("value") if str(i).isdigit()]
        item.assignees.set(User.objects.filter(pk__in=ids))
        return _render_item_cell(request, item, "assignees")
    if field == "assignee_toggle":
        if not value.isdigit():
            return HttpResponse("responsável inválido", status=400)
        user = User.objects.filter(pk=int(value), is_active=True).first()
        if user is None:
            return HttpResponse("responsável inválido", status=400)
        if item.assignees.filter(pk=user.pk).exists():
            item.assignees.remove(user)
        else:
            item.assignees.add(user)
        return _render_item_cell(request, item, "assignees")
    if field == "status_key":
        if value and not item.board.status_labels.filter(key=value).exists():
            return HttpResponse("status inválido", status=400)
    elif field == "priority":
        if value not in dict(PRIORITY_CHOICES):
            return HttpResponse("prioridade inválida", status=400)
    elif field == "name":
        value = value.strip()
        if not value or len(value) > 200:
            return HttpResponse("nome inválido", status=400)
    elif field == "due_date":
        if value.strip():
            parsed = _parse_date(value)
            if parsed is None:
                return HttpResponse("data inválida", status=400)
            value = parsed
        else:
            value = None
    setattr(item, field, value)
    item.save(update_fields=[field, "updated_at"])
    return _render_item_cell(request, item, field)


@menu_required("tarefas")
def item_updates(request, pk):
    item = get_object_or_404(Item, pk=pk)
    if request.method == "POST":
        body = (request.POST.get("body") or "").strip()
        if body:
            Update.objects.create(item=item, author=request.user, body=body)
    return render(request, "intranet/boards/_updates.html",
                  {"item": item, "updates": item.updates.select_related("author")})


# ---------------------------------------------------------------------------
# Colunas dinâmicas (Fase 2)
# ---------------------------------------------------------------------------
def _parse_dropdown_options(raw):
    """'uma opção por linha' -> [{'value': slug, 'label': linha}] sem duplicatas."""
    opts, seen = [], set()
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        value = slugify(line) or line
        if value in seen:
            continue
        seen.add(value)
        opts.append({"value": value, "label": line[:60]})
    return opts


@menu_required("tarefas")
@require_POST
def column_create(request, slug):
    board = get_object_or_404(Board, slug=slug)
    label = (request.POST.get("label") or "").strip()
    kind = request.POST.get("kind")
    if not label or kind not in DYNAMIC_COLUMN_KINDS:
        return HttpResponse("dados inválidos", status=400)
    base = slugify(label) or "coluna"
    key, n = base, 2
    while board.columns.filter(key=key).exists():
        key = f"{base}-{n}"
        n += 1
    settings = {}
    if kind == "dropdown":
        settings["options"] = _parse_dropdown_options(request.POST.get("options"))
    last = board.columns.order_by("-order").first()
    order = (last.order + 1) if last else 0
    BoardColumn.objects.create(
        board=board, key=key, label=label[:60], kind=kind,
        order=order, settings=settings, is_system=False,
    )
    messages.success(request, "Coluna adicionada.")
    return redirect("intranet:board_detail", slug=board.slug)


@menu_required("tarefas")
@require_POST
def column_edit(request, pk):
    col = get_object_or_404(BoardColumn, pk=pk)
    label = (request.POST.get("label") or "").strip()
    if label:
        col.label = label[:60]
    if col.kind == "dropdown" and not col.is_system and "options" in request.POST:
        col.settings = {"options": _parse_dropdown_options(request.POST.get("options"))}
    col.save()
    messages.success(request, "Coluna atualizada.")
    return redirect("intranet:board_detail", slug=col.board.slug)


@menu_required("tarefas")
@require_POST
def column_delete(request, pk):
    col = get_object_or_404(BoardColumn, pk=pk)
    if col.is_system:
        return HttpResponse("coluna de sistema não pode ser excluída", status=400)
    slug = col.board.slug
    col.delete()
    messages.success(request, "Coluna excluída.")
    return redirect("intranet:board_detail", slug=slug)


@menu_required("tarefas")
def board_kanban(request, slug):
    board = _board_with_data(slug)
    by_status = {}
    for group in board.groups.all():
        for item in group.items.all():
            by_status.setdefault(item.status_key, []).append(item)
    labels = list(board.status_labels.all())
    known = {s.key for s in labels}
    columns = [{"label": s, "items": by_status.get(s.key, [])} for s in labels]
    orphans = [i for key, items in by_status.items() if key not in known for i in items]
    return render(request, "intranet/boards/kanban.html", {
        "board": board, "columns": columns, "orphans": orphans,
        "nav": "tarefas", "view": "kanban",
    })


_MONTHS_PT = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
              "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


def _board_item_dates(item):
    """(início, fim) de um item para timeline/calendário. Usa prazo quando falta
    início e vice-versa; garante início <= fim."""
    s = item.start_date or item.due_date
    e = item.due_date or item.start_date
    if s and e and s > e:
        s, e = e, s
    return s, e


@menu_required("tarefas")
def board_timeline(request, slug):
    board = _board_with_data(slug)
    status_map = {s.key: s for s in board.status_labels.all()}
    today = timezone.localdate()

    dated, all_dates = [], []
    for group in board.groups.all():
        for item in group.items.all():
            s, e = _board_item_dates(item)
            if not s:
                continue
            dated.append((group, item, s, e))
            all_dates.extend([s, e])

    meta, groups_data = None, []
    if all_dates:
        DAY_PX, LEFT_W, ROW_H = 34, 220, 40
        range_start = min(all_dates) - timedelta(days=2)
        range_end = max(all_dates) + timedelta(days=2)
        total_days = (range_end - range_start).days + 1
        chart_width = total_days * DAY_PX

        days, months = [], []
        cur_month, month_start_idx = None, 0
        for i in range(total_days):
            d = range_start + timedelta(days=i)
            days.append({"num": d.day, "weekend": d.weekday() >= 5, "is_today": d == today})
            ym = (d.year, d.month)
            if ym != cur_month:
                if cur_month is not None:
                    months.append({"label": f"{_MONTHS_PT[cur_month[1]]} {cur_month[0]}",
                                   "left": month_start_idx * DAY_PX,
                                   "width": (i - month_start_idx) * DAY_PX})
                cur_month, month_start_idx = ym, i
        months.append({"label": f"{_MONTHS_PT[cur_month[1]]} {cur_month[0]}",
                       "left": month_start_idx * DAY_PX,
                       "width": (total_days - month_start_idx) * DAY_PX})

        g_map = {}
        for group, item, s, e in dated:
            label = status_map.get(item.status_key)
            g_map.setdefault(group.id, {"group": group, "bars": []})["bars"].append({
                "item": item,
                "left": (s - range_start).days * DAY_PX,
                "width": ((e - s).days + 1) * DAY_PX,
                "color": label.color if label else "#9ca3af",
                "start": s, "end": e,
            })
        groups_data = list(g_map.values())

        today_px = ((today - range_start).days * DAY_PX + DAY_PX // 2
                    if range_start <= today <= range_end else None)
        meta = {
            "days": days, "months": months, "day_px": DAY_PX, "left_w": LEFT_W,
            "row_h": ROW_H, "chart_width": chart_width, "total_w": LEFT_W + chart_width,
            "today_px": today_px,
        }

    return render(request, "intranet/boards/timeline.html", {
        "board": board, "groups_data": groups_data, "meta": meta,
        "nav": "tarefas", "view": "timeline",
    })


@menu_required("tarefas")
def board_calendar(request, slug):
    board = _board_with_data(slug)
    return render(request, "intranet/boards/calendar.html", {
        "board": board, "nav": "tarefas", "view": "calendario",
    })


@menu_required("tarefas")
def board_calendar_feed(request, slug):
    board = get_object_or_404(Board, slug=slug)
    status_map = {s.key: s for s in board.status_labels.all()}
    items = []
    for it in Item.objects.filter(board=board).filter(
            Q(due_date__isnull=False) | Q(start_date__isnull=False)):
        s, e = _board_item_dates(it)
        label = status_map.get(it.status_key)
        ev = {
            "title": it.name,
            "start": s.isoformat(),
            "allDay": True,
            "url": f"/intranet/itens/{it.pk}/editar/",
            "color": label.color if label else "#9ca3af",
            "textColor": "#ffffff",
        }
        if e and e != s:
            ev["end"] = (e + timedelta(days=1)).isoformat()  # FullCalendar: fim exclusivo
        items.append(ev)
    return JsonResponse(items, safe=False)


@menu_required("tarefas")
@require_POST
def item_move(request):
    """JSON {item_id, status_key?, group_id?, ordered_ids:[...]} — move/reordena no MESMO board."""
    try:
        data = json.loads(request.body or "{}")
        item_id = int(data["item_id"])
        ordered_ids = [int(i) for i in data.get("ordered_ids", [])]
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"ok": False, "error": "payload inválido"}, status=400)
    item = get_object_or_404(Item, pk=item_id)
    board = item.board
    status_provided = "status_key" in data
    status_key = (data.get("status_key") or "")
    group_id = data.get("group_id")
    # "" = coluna "Sem status" (limpa o status); valor não-vazio precisa existir no quadro
    if status_key and not board.status_labels.filter(key=status_key).exists():
        return JsonResponse({"ok": False, "error": "status inválido"}, status=400)
    if group_id and not board.groups.filter(pk=group_id).exists():
        return JsonResponse({"ok": False, "error": "grupo inválido"}, status=400)
    with transaction.atomic():
        if status_provided:
            item.status_key = status_key
        if group_id:
            item.group_id = int(group_id)
        item.save(update_fields=["status_key", "group", "updated_at"])
        # reordena apenas itens do mesmo board
        board_item_ids = set(board.items.values_list("pk", flat=True))
        for i, iid in enumerate(ordered_ids):
            if iid in board_item_ids:
                Item.objects.filter(pk=iid).update(order=i)
    return JsonResponse({"ok": True})


# ---------------------------------------------------------------------------
# Calendário
# ---------------------------------------------------------------------------
@menu_required("calendario")
def calendar(request):
    return render(request, "intranet/calendar/index.html", {"nav": "calendario"})


@menu_required("calendario")
def calendar_feed(request):
    items = []
    for e in Event.objects.all():
        items.append({
            "title": "📅 " + e.title,
            "start": e.start_at.isoformat(),
            "end": e.end_at.isoformat() if e.end_at else None,
            "url": f"/intranet/eventos/{e.pk}/editar/",
            "color": "#1e3a5f",
        })
    for it in Item.objects.filter(due_date__isnull=False).exclude(_done_item_q()):
        items.append({
            "title": "✓ " + it.name,
            "start": it.due_date.isoformat(),
            "allDay": True,
            "url": f"/intranet/itens/{it.pk}/editar/",
            "color": "#f0c300",
            "textColor": "#1a1a1a",
        })
    return JsonResponse(items, safe=False)


# ---------------------------------------------------------------------------
# Equipe / contas
# ---------------------------------------------------------------------------
@menu_required("equipe")
def team_list(request):
    members = TeamMember.objects.all()
    manage = is_manager(request.user)
    users = User.objects.filter(is_active=True).order_by("first_name", "username") if manage else None
    return render(request, "intranet/team/list.html", {
        "members": members, "users": users,
        "can_manage": manage, "nav": "equipe",
        "can_edit_equipe": can_edit_content(request.user, "equipe"),
    })


@manager_required
def user_form(request, pk=None):
    instance = get_object_or_404(User, pk=pk) if pk else None
    form = IntranetUserForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Conta salva.")
        return redirect("intranet:team_list")
    return render(request, "intranet/team/user_form.html",
                  {"form": form, "instance": instance, "nav": "equipe"})


# ---------------------------------------------------------------------------
# Conteúdo do site (CRUD genérico)
# ---------------------------------------------------------------------------
@menu_required("conteudo")
def content_index(request):
    configs = {c.slug: c for c in ContentCardConfig.objects.all()}

    def _card(slug, default_label, url, badge):
        d = cc.default_for(slug)
        cfg = configs.get(slug)
        return {
            "slug": slug,
            "url": url,
            "label": (cfg.label if cfg and cfg.label else default_label),
            "icon": (cfg.icon if cfg and cfg.icon else d["icon"]),
            "color": (cfg.color if cfg and cfg.color else d["color"]),
            "badge": badge,
        }

    cards = [
        _card(fc["slug"], fc["label"], reverse(fc["url_name"]), fc["badge"])
        for fc in cc.FIXED_CARDS
    ]
    for slug, cfg in CONTENT_REGISTRY.items():
        if can_edit_content(request.user, slug):
            cards.append(_card(
                slug, cfg["label"],
                reverse("intranet:content_list", args=[slug]),
                f'{cfg["model"].objects.count()} itens',
            ))

    return render(request, "intranet/content/index.html", {
        "cards": cards,
        "can_customize": is_manager(request.user),
        "icon_choices": cc.ICON_CHOICES,
        "color_palette": cc.COLOR_PALETTE,
        "nav": "conteudo",
    })


@manager_required
@require_POST
def content_card_save(request):
    """Upsert global de nome/ícone/cor de um bloco do painel (só gestor)."""
    slug = (request.POST.get("slug") or "").strip()
    if slug not in cc.CARD_DEFAULTS:
        raise Http404
    ContentCardConfig.objects.update_or_create(slug=slug, defaults={
        "label": (request.POST.get("label") or "").strip()[:120],
        "icon": cc.clean_icon(request.POST.get("icon")),
        "color": cc.clean_color(request.POST.get("color")),
    })
    messages.success(request, "Bloco atualizado.")
    return redirect("intranet:content_index")


def _get_cfg_or_404(request, slug):
    cfg = CONTENT_REGISTRY.get(slug)
    if not cfg:
        raise Http404
    if not can_edit_content(request.user, slug):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    return cfg


@intranet_required
def content_list(request, slug):
    cfg = _get_cfg_or_404(request, slug)
    objects = cfg["model"].objects.all()
    return render(request, "intranet/content/list.html",
                  {"cfg": cfg, "slug": slug, "objects": objects, "nav": "conteudo"})


@intranet_required
def content_form(request, slug, pk=None):
    cfg = _get_cfg_or_404(request, slug)
    model = cfg["model"]
    instance = get_object_or_404(model, pk=pk) if pk else None
    FormClass = _content_form_class(model)
    form = FormClass(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{cfg['label']}: registro salvo.")
        return redirect("intranet:content_list", slug=slug)
    return render(request, "intranet/content/form.html",
                  {"cfg": cfg, "slug": slug, "form": form, "instance": instance, "nav": "conteudo"})


@intranet_required
@require_POST
def content_delete(request, slug, pk):
    cfg = _get_cfg_or_404(request, slug)
    get_object_or_404(cfg["model"], pk=pk).delete()
    messages.success(request, f"{cfg['label']}: registro excluído.")
    return redirect("intranet:content_list", slug=slug)


# ---------------------------------------------------------------------------
# Menu do topo do site (NavItem): ligar/desligar, reordenar, criar links
# ---------------------------------------------------------------------------
@menu_required("conteudo")
def menu_list(request):
    # Itens de topo (sem pai), em ordem; os sub-itens vão aninhados no template.
    tops = NavItem.objects.filter(parent__isnull=True).order_by("order", "id")
    rows = []
    for item in tops:
        children = list(item.children.order_by("order", "id")) if item.kind == "social" else []
        rows.append({"item": item, "children": children})
    return render(request, "intranet/menu/list.html", {"rows": rows, "nav": "conteudo"})


@menu_required("conteudo")
def menu_form(request, pk=None):
    instance = get_object_or_404(NavItem, pk=pk) if pk else None
    form = NavItemForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if obj.order == 0 and not instance:
            last = NavItem.objects.order_by("-order").first()
            obj.order = (last.order + 1) if last else 0
        obj.save()
        messages.success(request, "Menu: item salvo.")
        return redirect("intranet:menu_list")
    return render(request, "intranet/menu/form.html",
                  {"form": form, "instance": instance, "nav": "conteudo"})


@menu_required("conteudo")
@require_POST
def menu_toggle(request, pk):
    """Liga/desliga um item do menu com um clique (sem recarregar a página)."""
    item = get_object_or_404(NavItem, pk=pk)
    item.active = not item.active
    item.save(update_fields=["active"])
    return JsonResponse({"ok": True, "active": item.active})


@menu_required("conteudo")
@require_POST
def menu_delete(request, pk):
    get_object_or_404(NavItem, pk=pk).delete()
    messages.success(request, "Menu: item excluído.")
    return redirect("intranet:menu_list")


@menu_required("conteudo")
@require_POST
def menu_reorder(request):
    """Recebe {ordered_ids: [...]} e grava a nova ordem dos itens de topo."""
    try:
        ids = json.loads(request.body).get("ordered_ids", [])
    except (ValueError, TypeError):
        return JsonResponse({"ok": False}, status=400)
    for position, pk in enumerate(ids):
        NavItem.objects.filter(pk=pk).update(order=position)
    return JsonResponse({"ok": True})
