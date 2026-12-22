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
    "clima":          {"title": "Previsão do tempo",  "icon": "fa-solid fa-cloud-sun",      "size": "md"},
    "calendario":     {"title": "Calendário",         "icon": "fa-solid fa-calendar",       "size": "md"},
    "itens-projetos": {"title": "Itens dos projetos", "icon": "fa-solid fa-diagram-project","size": "md"},
    "midia-recente":  {"title": "Fotos / Mídia recente","icon": "fa-solid fa-images",       "size": "lg"},
    "notas":          {"title": "Notas rápidas",      "icon": "fa-solid fa-note-sticky",    "size": "md"},
    "links":          {"title": "Links úteis",        "icon": "fa-solid fa-link",           "size": "md"},
}

# Widgets ligados por padrão (quando o usuário ainda não personalizou), em ordem.
DEFAULT_ORDER = ["boas-vindas", "mural", "panorama", "avisos-tarefas", "eventos", "repositorio"]


def sanitize_order(order, known):
    """Mantém só chaves conhecidas, sem duplicatas, preservando a ordem dada."""
    seen, out = set(), []
    for key in order or []:
        if key in known and key not in seen:
            out.append(key)
            seen.add(key)
    return out
