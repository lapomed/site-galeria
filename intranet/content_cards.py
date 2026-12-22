"""Dados e helpers do painel "Conteúdo do site" estilo iCloud.

Defaults (ícone Font Awesome + cor) por bloco, cards fixos (não-model),
opções do seletor de ícone e paleta de cores, e saneamento de entrada.
Sem importar `views` (evita import circular — os rótulos padrão do
CONTENT_REGISTRY são resolvidos na view).
"""
import re

# Paleta estilo iCloud (hex) — usada como fundo do quadradinho do ícone.
COLOR_PALETTE = [
    "#0A84FF",  # azul
    "#5E5CE6",  # índigo
    "#BF5AF2",  # roxo
    "#FF375F",  # rosa
    "#FF453A",  # vermelho
    "#FF9F0A",  # laranja
    "#FFD60A",  # amarelo
    "#30D158",  # verde
    "#40C8E0",  # ciano
    "#63E6BE",  # menta
    "#AC8E68",  # marrom
    "#8E8E93",  # cinza
]

DEFAULT_COLOR = "#0A84FF"
DEFAULT_ICON = "fa-solid fa-folder"

# Cards fixos (não vêm do CONTENT_REGISTRY): slug, destino, selo e rótulo padrão.
FIXED_CARDS = [
    {"slug": "menu-topo", "url_name": "intranet:menu_list",
     "badge": "ligar/desligar", "label": "Menu do topo do site"},
    {"slug": "acervo-publico", "url_name": "repositorio:acervo_list",
     "badge": "curadoria", "label": "Acervo público"},
]

# Default {icon, color} por slug (fixos + slugs do CONTENT_REGISTRY).
CARD_DEFAULTS = {
    "menu-topo":        {"icon": "fa-solid fa-compass",            "color": "#0A84FF"},
    "acervo-publico":   {"icon": "fa-solid fa-building-columns",   "color": "#40C8E0"},
    "projetos":         {"icon": "fa-solid fa-diagram-project",    "color": "#5E5CE6"},
    "artefatos":        {"icon": "fa-solid fa-shapes",             "color": "#FF9F0A"},
    "colecoes":         {"icon": "fa-solid fa-folder-open",        "color": "#FFD60A"},
    "visitas-3d":       {"icon": "fa-solid fa-vr-cardboard",       "color": "#BF5AF2"},
    "categorias-3d":    {"icon": "fa-solid fa-tags",               "color": "#FF375F"},
    "slides":           {"icon": "fa-solid fa-house",              "color": "#30D158"},
    "video-home":       {"icon": "fa-solid fa-film",               "color": "#FF453A"},
    "quem-somos-home":  {"icon": "fa-solid fa-landmark",           "color": "#64D2FF"},
    "hub":              {"icon": "fa-solid fa-graduation-cap",     "color": "#0A84FF"},
    "publicacoes":      {"icon": "fa-solid fa-book",               "color": "#AC8E68"},
    "lcp":              {"icon": "fa-solid fa-scroll",             "color": "#FF9F0A"},
    "equipe":           {"icon": "fa-solid fa-users",              "color": "#5E5CE6"},
    "secoes-sobre":     {"icon": "fa-solid fa-file-lines",         "color": "#8E8E93"},
    "linha-do-tempo":   {"icon": "fa-solid fa-clock-rotate-left",  "color": "#30D158"},
    "areas-pesquisa":   {"icon": "fa-solid fa-flask",              "color": "#BF5AF2"},
    "parcerias":        {"icon": "fa-solid fa-handshake",          "color": "#FF375F"},
    "coalitvs-grupos":  {"icon": "fa-solid fa-globe",              "color": "#40C8E0"},
    "coalitvs-membros": {"icon": "fa-solid fa-user-group",         "color": "#63E6BE"},
    "redes":            {"icon": "fa-solid fa-share-nodes",        "color": "#0A84FF"},
    "contato":          {"icon": "fa-solid fa-envelope",           "color": "#FF453A"},
}

# Lista curada de ícones FA pro seletor (buscável por palavra no nome).
ICON_CHOICES = [
    "fa-solid fa-folder", "fa-solid fa-folder-open", "fa-solid fa-folder-tree",
    "fa-solid fa-file", "fa-solid fa-file-lines", "fa-solid fa-file-pdf",
    "fa-solid fa-book", "fa-solid fa-book-open", "fa-solid fa-bookmark",
    "fa-solid fa-scroll", "fa-solid fa-newspaper", "fa-solid fa-pen",
    "fa-solid fa-pen-nib", "fa-solid fa-pencil", "fa-solid fa-quote-left",
    "fa-solid fa-landmark", "fa-solid fa-building-columns", "fa-solid fa-monument",
    "fa-solid fa-archway", "fa-solid fa-dungeon", "fa-solid fa-torii-gate",
    "fa-solid fa-place-of-worship", "fa-solid fa-mosque", "fa-solid fa-church",
    "fa-solid fa-shapes", "fa-solid fa-cube", "fa-solid fa-cubes",
    "fa-solid fa-gem", "fa-solid fa-crown", "fa-solid fa-ring",
    "fa-solid fa-vr-cardboard", "fa-solid fa-glasses", "fa-solid fa-camera",
    "fa-solid fa-film", "fa-solid fa-video", "fa-solid fa-photo-film",
    "fa-solid fa-image", "fa-solid fa-images", "fa-solid fa-panorama",
    "fa-solid fa-map", "fa-solid fa-map-location-dot", "fa-solid fa-location-dot",
    "fa-solid fa-compass", "fa-solid fa-globe", "fa-solid fa-earth-americas",
    "fa-solid fa-house", "fa-solid fa-house-chimney", "fa-solid fa-sitemap",
    "fa-solid fa-diagram-project", "fa-solid fa-layer-group", "fa-solid fa-table-cells",
    "fa-solid fa-tags", "fa-solid fa-tag", "fa-solid fa-hashtag",
    "fa-solid fa-users", "fa-solid fa-user-group", "fa-solid fa-user",
    "fa-solid fa-user-tie", "fa-solid fa-people-group", "fa-solid fa-person-chalkboard",
    "fa-solid fa-graduation-cap", "fa-solid fa-school", "fa-solid fa-chalkboard",
    "fa-solid fa-flask", "fa-solid fa-microscope", "fa-solid fa-dna",
    "fa-solid fa-atom", "fa-solid fa-magnifying-glass", "fa-solid fa-lightbulb",
    "fa-solid fa-handshake", "fa-solid fa-link", "fa-solid fa-share-nodes",
    "fa-solid fa-envelope", "fa-solid fa-phone", "fa-solid fa-address-card",
    "fa-solid fa-clock", "fa-solid fa-clock-rotate-left", "fa-solid fa-calendar",
    "fa-solid fa-calendar-days", "fa-solid fa-star", "fa-solid fa-heart",
    "fa-solid fa-trophy", "fa-solid fa-award", "fa-solid fa-medal",
    "fa-solid fa-gear", "fa-solid fa-sliders", "fa-solid fa-toolbox",
    "fa-solid fa-palette", "fa-solid fa-brush", "fa-solid fa-feather",
    "fa-solid fa-trowel", "fa-solid fa-hammer", "fa-solid fa-screwdriver-wrench",
    "fa-solid fa-box-archive", "fa-solid fa-boxes-stacked", "fa-solid fa-warehouse",
    "fa-solid fa-database", "fa-solid fa-server", "fa-solid fa-cloud",
    "fa-solid fa-chart-line", "fa-solid fa-chart-pie", "fa-solid fa-list",
]

_ICON_RE = re.compile(r"^fa-[a-z0-9 -]+$")
_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_icon(value):
    """Devolve a classe FA se for válida, senão '' (cai no default)."""
    value = (value or "").strip()
    return value if _ICON_RE.match(value) else ""


def clean_color(value):
    """Devolve a cor #RRGGBB se for válida, senão '' (cai no default)."""
    value = (value or "").strip()
    return value if _COLOR_RE.match(value) else ""


def default_for(slug):
    """{icon, color} padrão de um slug (fallback global se desconhecido)."""
    return CARD_DEFAULTS.get(slug, {"icon": DEFAULT_ICON, "color": DEFAULT_COLOR})
