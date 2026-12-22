from django.conf import settings
from django.db import models
from django.utils.text import slugify


class IntranetAccess(models.Model):
    """Acesso de um usuário à intranet, com permissão por menu e por tipo de conteúdo.

    Quem NÃO tem um registro destes (e não é superuser) não entra na intranet.
    """
    # menus simples (além do Painel, sempre liberado)
    MENU_FIELDS = ["menu_eventos", "menu_tarefas", "menu_calendario",
                   "menu_repositorio", "menu_equipe"]
    # mapa slug do tipo de conteúdo -> campo do modelo
    CONTENT_FIELD = {
        "projetos": "content_projetos",
        "colecoes": "content_colecoes",
        "visitas-3d": "content_visitas3d",
        "slides": "content_slides",
        "publicacoes": "content_publicacoes",
        "equipe": "content_equipe",
    }

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="intranet_access", verbose_name="Usuário",
    )
    is_manager = models.BooleanField(
        default=False, verbose_name="Gestor",
        help_text="Pode gerenciar contas e editar TODO o conteúdo do site. Vê todos os menus.",
    )
    # menus
    menu_eventos = models.BooleanField(default=True, verbose_name="Menu: Eventos")
    menu_tarefas = models.BooleanField(default=True, verbose_name="Menu: Tarefas")
    menu_calendario = models.BooleanField(default=True, verbose_name="Menu: Calendário")
    menu_repositorio = models.BooleanField(default=False, verbose_name="Menu: Repositório de Arquivos")
    menu_equipe = models.BooleanField(default=False, verbose_name="Menu: Equipe")
    # conteúdo do site — por tipo
    content_projetos = models.BooleanField(default=False, verbose_name="Conteúdo: Projetos")
    content_colecoes = models.BooleanField(default=False, verbose_name="Conteúdo: Coleções")
    content_visitas3d = models.BooleanField(default=False, verbose_name="Conteúdo: Visitas 3D")
    content_slides = models.BooleanField(default=False, verbose_name="Conteúdo: Slides")
    content_publicacoes = models.BooleanField(default=False, verbose_name="Conteúdo: Publicações")
    content_equipe = models.BooleanField(default=False, verbose_name="Conteúdo: Equipe")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Acesso à intranet"
        verbose_name_plural = "Acessos à intranet"

    def __str__(self):
        return f"Acesso de {self.user}"

    def has_any_content(self):
        return any(getattr(self, f) for f in self.CONTENT_FIELD.values())

    def can(self, menu_key):
        """Pode acessar o menu do topo? Gestor pode tudo; Painel sempre liberado."""
        if self.is_manager or menu_key == "dashboard":
            return True
        if menu_key == "conteudo":
            return self.has_any_content()
        return bool(getattr(self, f"menu_{menu_key}", False))

    def can_content(self, slug):
        """Pode editar este tipo de conteúdo do site?"""
        if self.is_manager:
            return True
        field = self.CONTENT_FIELD.get(slug)
        return bool(field and getattr(self, field, False))


class Task(models.Model):
    PRIORITY_CHOICES = [
        ('baixa', 'Baixa'),
        ('media', 'Média'),
        ('alta', 'Alta'),
    ]
    STATUS_CHOICES = [
        ('todo', 'A fazer'),
        ('doing', 'Fazendo'),
        ('done', 'Concluído'),
    ]

    title = models.CharField(max_length=200, verbose_name="Título")
    description = models.TextField(blank=True, verbose_name="Descrição")
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='tasks',
        verbose_name="Responsáveis",
    )
    due_date = models.DateField(null=True, blank=True, verbose_name="Prazo")
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='media', verbose_name="Prioridade")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='todo', verbose_name="Status")
    related_event = models.ForeignKey(
        'core.Event', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='tasks', verbose_name="Evento relacionado",
    )
    related_project = models.ForeignKey(
        'core.Project', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='tasks', verbose_name="Projeto relacionado",
    )
    order = models.IntegerField(default=0, verbose_name="Ordem na coluna")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='tasks_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = "Tarefa"
        verbose_name_plural = "Tarefas"

    def __str__(self):
        return self.title


# ---------------------------------------------------------------------------
# Gerenciador de quadros (estilo Monday) — v1 híbrida
# ---------------------------------------------------------------------------
PRIORITY_CHOICES = [
    ('baixa', 'Baixa'),
    ('media', 'Média'),
    ('alta', 'Alta'),
]

# Paleta sóbria dos status padrão de um quadro novo / da migração.
DEFAULT_STATUS_LABELS = [
    {"key": "todo", "title": "A fazer", "color": "#6b7280", "is_done": False},
    {"key": "doing", "title": "Fazendo", "color": "#f0c300", "is_done": False},
    {"key": "done", "title": "Concluído", "color": "#3f7d5c", "is_done": True},
]

# --- Fase 2: colunas dinâmicas (EAV) -------------------------------------
COLUMN_KIND_CHOICES = [
    ('text', 'Texto'),
    ('number', 'Número'),
    ('date', 'Data'),
    ('status', 'Status'),
    ('people', 'Pessoas'),
    ('priority', 'Prioridade'),
    ('dropdown', 'Seleção'),
    ('checkbox', 'Checkbox'),
    ('link', 'Link'),
]
# Colunas de sistema criadas em todo quadro — gravam nos campos NATIVOS do Item.
# (mantém Kanban/Painel/Calendário intactos)
SYSTEM_COLUMNS = [
    {"key": "name",      "label": "Item",         "kind": "text",     "field": "name"},
    {"key": "status",    "label": "Status",       "kind": "status",   "field": "status_key"},
    {"key": "assignees", "label": "Responsáveis", "kind": "people",   "field": "assignees"},
    {"key": "due_date",  "label": "Prazo",        "kind": "date",     "field": "due_date"},
    {"key": "priority",  "label": "Prioridade",   "kind": "priority", "field": "priority"},
]
# Tipos que o usuário pode CRIAR (gravados em ItemValue, EAV puro).
DYNAMIC_COLUMN_KINDS = ["text", "number", "date", "dropdown", "checkbox", "link", "people"]


class Board(models.Model):
    name = models.CharField(max_length=200, verbose_name="Nome")
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField(blank=True, verbose_name="Descrição")
    color = models.CharField(max_length=7, default="#f0c300", verbose_name="Cor")
    related_project = models.ForeignKey(
        'core.Project', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='boards', verbose_name="Projeto relacionado",
    )
    related_event = models.ForeignKey(
        'core.Event', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='boards', verbose_name="Evento relacionado",
    )
    order = models.IntegerField(default=0)
    archived = models.BooleanField(default=False, verbose_name="Arquivado")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='boards_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = "Quadro"
        verbose_name_plural = "Quadros"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "quadro"
            candidate = base
            n = 2
            qs = Board.objects.exclude(pk=self.pk)
            while qs.filter(slug=candidate).exists():
                candidate = f"{base}-{n}"
                n += 1
            self.slug = candidate
        super().save(*args, **kwargs)


class StatusLabel(models.Model):
    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name='status_labels')
    key = models.SlugField(max_length=50)
    title = models.CharField(max_length=60, verbose_name="Rótulo")
    color = models.CharField(max_length=7, default="#6b7280", verbose_name="Cor")
    order = models.IntegerField(default=0)
    is_done = models.BooleanField(default=False, verbose_name="É 'concluído'")

    class Meta:
        ordering = ['order']
        unique_together = (('board', 'key'),)
        verbose_name = "Rótulo de status"
        verbose_name_plural = "Rótulos de status"

    def __str__(self):
        return f"{self.title} ({self.board_id})"


class Group(models.Model):
    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name='groups')
    name = models.CharField(max_length=200, verbose_name="Grupo")
    color = models.CharField(max_length=7, default="#9aa0a6", verbose_name="Cor")
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ['order']
        verbose_name = "Grupo"
        verbose_name_plural = "Grupos"

    def __str__(self):
        return self.name


class Item(models.Model):
    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name='items')
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='items')
    name = models.CharField(max_length=200, verbose_name="Item")
    description = models.TextField(blank=True, verbose_name="Descrição")
    status_key = models.SlugField(max_length=50, blank=True, verbose_name="Status")
    assignees = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='board_items',
        verbose_name="Responsáveis",
    )
    start_date = models.DateField(null=True, blank=True, verbose_name="Início")
    due_date = models.DateField(null=True, blank=True, verbose_name="Prazo")
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='media', verbose_name="Prioridade")
    related_project = models.ForeignKey(
        'core.Project', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='board_items', verbose_name="Projeto relacionado",
    )
    related_event = models.ForeignKey(
        'core.Event', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='board_items', verbose_name="Evento relacionado",
    )
    order = models.IntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='board_items_created',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = "Item"
        verbose_name_plural = "Itens"

    def __str__(self):
        return self.name


class Update(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='updates')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='board_updates',
    )
    body = models.TextField(verbose_name="Comentário")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = "Comentário"
        verbose_name_plural = "Comentários"

    def __str__(self):
        return f"Update #{self.pk} de {self.author_id}"


class BoardColumn(models.Model):
    """Coluna de um quadro. Colunas de sistema (is_system) gravam nos campos
    nativos do Item; colunas dinâmicas guardam o valor em ItemValue."""
    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name='columns')
    key = models.SlugField(max_length=50)
    label = models.CharField(max_length=60, verbose_name="Coluna")
    kind = models.CharField(max_length=12, choices=COLUMN_KIND_CHOICES, default='text')
    order = models.IntegerField(default=0)
    settings = models.JSONField(default=dict, blank=True)  # ex.: {"options": [{"value","label"}]}
    is_system = models.BooleanField(default=False)
    field = models.SlugField(max_length=30, blank=True)  # campo nativo do Item (colunas de sistema)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']
        unique_together = (('board', 'key'),)
        verbose_name = "Coluna"
        verbose_name_plural = "Colunas"

    def __str__(self):
        return f"{self.label} ({self.board_id})"


class ItemValue(models.Model):
    """Valor de uma célula (item × coluna dinâmica). value = {"v": ...}."""
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name='values')
    column = models.ForeignKey(BoardColumn, on_delete=models.CASCADE, related_name='values')
    value = models.JSONField(default=dict, blank=True)

    class Meta:
        unique_together = (('item', 'column'),)
        verbose_name = "Valor de célula"
        verbose_name_plural = "Valores de célula"

    def __str__(self):
        return f"{self.item_id}/{self.column_id}"


class MuralPost(models.Model):
    """Recado do mural coletivo do painel da intranet.

    Compartilhado: todos os usuários da intranet veem os mesmos recados.
    Apaga quem escreveu (autor) ou um gestor.
    """
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="mural_posts", verbose_name="Autor",
    )
    body = models.TextField(verbose_name="Recado")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Recado do mural"
        verbose_name_plural = "Recados do mural"

    def __str__(self):
        return f"Recado #{self.pk} de {self.author_id}"


def seed_board_columns(board, Column=None):
    """Cria as colunas de sistema de um quadro (idempotente).

    Aceita ``Column`` explícito para uso dentro de migrations (modelo histórico).
    """
    Column = Column or BoardColumn
    for i, spec in enumerate(SYSTEM_COLUMNS):
        Column.objects.get_or_create(
            board=board, key=spec["key"],
            defaults={
                "label": spec["label"], "kind": spec["kind"], "field": spec["field"],
                "order": i, "is_system": True, "active": True,
            },
        )


def seed_default_board(apps):
    """Cria o quadro padrão 'Tarefas gerais' e migra os Task existentes para itens.

    Idempotente: se o board de slug 'tarefas-gerais' já existe, não faz nada.
    Recebe ``apps`` (registro de models) para ser seguro dentro de migrations.
    """
    Board = apps.get_model("intranet", "Board")
    StatusLabel = apps.get_model("intranet", "StatusLabel")
    Group = apps.get_model("intranet", "Group")
    Item = apps.get_model("intranet", "Item")
    Task = apps.get_model("intranet", "Task")

    if Board.objects.filter(slug="tarefas-gerais").exists():
        return

    first_super = None
    try:
        User = apps.get_model("auth", "User")
        first_super = User.objects.filter(is_superuser=True).order_by("pk").first()
    except LookupError:
        pass

    board = Board.objects.create(
        name="Tarefas gerais", slug="tarefas-gerais",
        description="Quadro padrão criado a partir das tarefas existentes.",
        created_by=first_super,
    )
    for i, spec in enumerate(DEFAULT_STATUS_LABELS):
        StatusLabel.objects.create(board=board, order=i, **spec)
    group = Group.objects.create(board=board, name="Geral", order=0)

    for task in Task.objects.all().order_by("order", "created_at"):
        item = Item.objects.create(
            board=board, group=group,
            name=task.title, description=task.description or "",
            status_key=task.status, priority=task.priority,
            due_date=task.due_date,
            related_event=task.related_event, related_project=task.related_project,
            order=task.order, created_by=task.created_by,
        )
        item.assignees.set(task.assignees.all())
        # preserva a data original (auto_now_add sobrescreve no create)
        Item.objects.filter(pk=item.pk).update(created_at=task.created_at)


class ContentCardConfig(models.Model):
    """Personalização global (nome/ícone/cor) de um bloco do painel "Conteúdo do site".

    1 linha por slug (card do CONTENT_REGISTRY ou card fixo). Campos em branco
    caem no default definido em `intranet/content_cards.py`.
    """
    slug = models.CharField(max_length=60, unique=True, verbose_name="Bloco")
    label = models.CharField(max_length=120, blank=True, verbose_name="Nome")
    icon = models.CharField(max_length=60, blank=True, verbose_name="Ícone (classe Font Awesome)")
    color = models.CharField(max_length=7, blank=True, verbose_name="Cor (#RRGGBB)")
    order = models.IntegerField(default=0, verbose_name="Ordem")

    class Meta:
        ordering = ["order", "slug"]
        verbose_name = "Bloco do painel de conteúdo"
        verbose_name_plural = "Blocos do painel de conteúdo"

    def __str__(self):
        return self.label or self.slug


class DashboardLayout(models.Model):
    """Layout do painel estilo Apple por usuário: ordem dos widgets habilitados."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, related_name="dashboard_layout", on_delete=models.CASCADE,
    )
    order = models.JSONField(default=list, verbose_name="Ordem dos widgets")
    # Override por widget: {"<key>": {"cols":1-3,"rows":1-2,"color":"#hex","icon":"fa-..."}}
    settings = models.JSONField(default=dict, blank=True, verbose_name="Ajustes dos widgets")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Layout do painel"
        verbose_name_plural = "Layouts do painel"

    def __str__(self):
        return f"Painel de {self.user}"


class QuickNote(models.Model):
    """Bloco de anotações pessoais do painel (uma por usuário)."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, related_name="quick_note", on_delete=models.CASCADE,
    )
    body = models.TextField(blank=True, verbose_name="Anotações")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Nota de {self.user}"


class UserLink(models.Model):
    """Link útil configurável no painel (por usuário)."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="dashboard_links", on_delete=models.CASCADE,
    )
    label = models.CharField(max_length=120, verbose_name="Nome")
    url = models.URLField(max_length=500, verbose_name="Endereço")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Link do painel"
        verbose_name_plural = "Links do painel"

    def __str__(self):
        return self.label


class Note(models.Model):
    """Nota do app 'Notes' (estilo Apple Notes), por usuário.

    Checklists são linhas `- [ ] ` / `- [x] ` dentro de ``body`` (renderizadas como
    caixas marcáveis no app). Lixeira = soft delete via ``trashed_at``.
    ``show_in_quick`` faz a nota aparecer também no widget 'Notas rápidas'.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="notes", on_delete=models.CASCADE,
    )
    title = models.CharField(max_length=200, blank=True, verbose_name="Título")
    body = models.TextField(blank=True, verbose_name="Conteúdo")
    pinned = models.BooleanField(default=False, verbose_name="Fixada")
    show_in_quick = models.BooleanField(default=False, verbose_name="Exibir em Notas rápidas")
    trashed_at = models.DateTimeField(null=True, blank=True, verbose_name="Enviada à lixeira em")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-pinned", "-updated_at", "-id"]
        verbose_name = "Nota"
        verbose_name_plural = "Notas"

    def __str__(self):
        return self.title or "(sem título)"

    def snippet(self, length=60):
        """Prévia do corpo sem os marcadores de checklist, em uma linha."""
        import re
        text = re.sub(r"- \[[ xX]\] ", "", self.body or "")
        text = " ".join(text.split())
        return text[:length]


class UserShortcut(models.Model):
    """Atalho do widget 'Atalhos' do painel (por usuário). Interno (target de um
    catálogo de telas) ou externo (URL colada). Cor e ícone editáveis."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="dashboard_shortcuts", on_delete=models.CASCADE,
    )
    label = models.CharField(max_length=80, verbose_name="Nome")
    icon = models.CharField(max_length=60, default="fa-solid fa-link")
    color = models.CharField(max_length=7, default="#0A84FF")
    target = models.CharField(max_length=40, blank=True, verbose_name="Destino interno")
    external_url = models.URLField(max_length=500, blank=True, verbose_name="URL externa")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Atalho do painel"
        verbose_name_plural = "Atalhos do painel"

    def __str__(self):
        return self.label
