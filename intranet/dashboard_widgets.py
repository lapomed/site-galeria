"""Registro dos widgets do painel principal (estilo Apple).

Só a parte "core" (widgets bespoke). Os widgets de conteúdo (`content:<slug>`)
são montados na view `dashboard`, que tem acesso ao CONTENT_REGISTRY — assim
evitamos import circular (views importa este módulo).
"""

# chave -> {title, icon (Font Awesome), size}. size: "sm"|"md" = 1 coluna, "lg" = 2 colunas.
CORE_WIDGETS = {
    "boas-vindas":    {"title": "Boas-vindas",        "icon": "fa-solid fa-hand-sparkles",  "size": "md"},
    "mural":          {"title": "Mural da equipe",    "icon": "fa-solid fa-thumbtack",      "size": "lg"},
    "panorama":       {"title": "Panorama",           "icon": "fa-solid fa-chart-simple",   "size": "md"},
    "avisos-tarefas": {"title": "Avisos & Tarefas",   "icon": "fa-solid fa-list-check",     "size": "md"},
    "eventos":        {"title": "Próximos eventos",   "icon": "fa-solid fa-calendar-days",  "size": "md"},
    "repositorio":    {"title": "Repositório",        "icon": "fa-solid fa-folder-open",    "size": "md"},
    "equipe":         {"title": "Equipe",             "icon": "fa-solid fa-users",          "size": "md"},
    "atalhos":        {"title": "Atalhos",            "icon": "fa-solid fa-compass",        "size": "md"},
    "relogio":        {"title": "Relógio",            "icon": "fa-solid fa-clock",          "size": "sm"},
    "relogio-analogico": {"title": "Relógio analógico","icon": "fa-regular fa-clock",        "size": "sm"},
    "calculadora":    {"title": "Calculadora",        "icon": "fa-solid fa-calculator",     "size": "sm"},
    "notes":          {"title": "Notes",              "icon": "fa-solid fa-pen-to-square",  "size": "md"},
    "clima":          {"title": "Previsão do tempo",  "icon": "fa-solid fa-cloud-sun",      "size": "md"},
    "calendario":     {"title": "Calendário",         "icon": "fa-solid fa-calendar",       "size": "md"},
    "itens-projetos": {"title": "Itens dos projetos", "icon": "fa-solid fa-diagram-project","size": "md"},
    "midia-recente":  {"title": "Fotos / Mídia recente","icon": "fa-solid fa-images",       "size": "lg"},
    "notas":          {"title": "Notas rápidas",      "icon": "fa-solid fa-note-sticky",    "size": "md"},
    "links":          {"title": "Links úteis",        "icon": "fa-solid fa-link",           "size": "md"},
}

# Widgets ligados por padrão (quando o usuário ainda não personalizou), em ordem.
DEFAULT_ORDER = ["boas-vindas", "mural", "panorama", "avisos-tarefas", "eventos", "repositorio"]

# --- Tamanho dos widgets na grade (largura em colunas, altura em linhas) -------
WIDGET_COLS = (1, 2, 3)
WIDGET_ROWS = (1, 2)
# default (cols, rows) derivado do "size" legado de cada widget
DEFAULT_SPAN = {"sm": (1, 1), "md": (1, 2), "lg": (2, 2)}


def clamp_cols(value, fallback=1):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return fallback
    return v if v in WIDGET_COLS else fallback


def clamp_rows(value, fallback=1):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return fallback
    return v if v in WIDGET_ROWS else fallback


def default_span(size):
    return DEFAULT_SPAN.get(size, (1, 1))


# --- Catálogo de destinos internos para o widget Atalhos ----------------------
# key -> {label, icon (FA), color, url (nome de rota Django)}
SHORTCUT_TARGETS = {
    "projetos":   {"label": "Projetos",   "icon": "fa-solid fa-diagram-project", "color": "#0A84FF", "url": "intranet:boards_list"},
    "eventos":    {"label": "Eventos",    "icon": "fa-solid fa-calendar-days",   "color": "#FF375F", "url": "intranet:events_list"},
    "arquivos":   {"label": "Arquivos",   "icon": "fa-solid fa-folder-open",     "color": "#30B0C7", "url": "repositorio:index"},
    "conteudo":   {"label": "Conteúdo",   "icon": "fa-solid fa-sliders",         "color": "#BF5AF2", "url": "intranet:content_index"},
    "equipe":     {"label": "Equipe",     "icon": "fa-solid fa-users",           "color": "#30D158", "url": "intranet:team_list"},
    "calendario": {"label": "Calendário", "icon": "fa-solid fa-calendar",        "color": "#5E5CE6", "url": "intranet:calendar"},
    "tarefas":    {"label": "Tarefas",    "icon": "fa-solid fa-list-check",      "color": "#FF9F0A", "url": "intranet:tasks_board"},
}
# Atalhos semeados quando o usuário ainda não personalizou os seus.
DEFAULT_SHORTCUTS = ["projetos", "eventos", "arquivos", "conteudo"]


def sanitize_order(order, known):
    """Mantém só chaves conhecidas, sem duplicatas, preservando a ordem dada."""
    seen, out = set(), []
    for key in order or []:
        if key in known and key not in seen:
            out.append(key)
            seen.add(key)
    return out
