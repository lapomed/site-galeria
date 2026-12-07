# Gerenciador de Tarefas/Projetos (estilo Monday) — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans para implementar
> task-a-task. Passos usam checkbox (`- [ ]`).

**Goal:** Entregar a v1 do gerenciador de quadros estilo Monday dentro da intranet LAPOMED: quadros com
grupos, itens, status configurável por quadro, visões Tabela e Kanban, comentários por item, migrando os
`Task` existentes — herdando o layout da intranet.

**Architecture:** Novos modelos híbridos (`Board`/`StatusLabel`/`Group`/`Item`/`Update`) em `intranet/`,
com colunas fixas como campos reais no `Item` (sem EAV na v1). Views server-rendered sob `/intranet/quadros/`
e `/intranet/itens/`, gated por `@menu_required("tarefas")`, com edição inline e drag-drop via HTMX + Alpine
(molde = `task_move`). Templates herdam `base_intranet.html`.

**Tech Stack:** Django 5.2+, Tailwind (via `tailwind_css`), DaisyUI, HTMX + Alpine (CDN), SQLite (dev) /
PostgreSQL (prod). Testes: `django.test.TestCase` em `intranet/tests.py` (suite já existe).

**Spec:** `docs/superpowers/specs/2026-11-30-intranet-gerenciador-monday-design.md`

## Global Constraints

- Idioma de toda UI e copy: **pt-br**. Fontes Cinzel (serifada) + Lato; acento `lapomed-gold` `#f0c300`.
- Deps Python via **UV** (`uv run python manage.py ...`); porta 4008; timezone America/Sao_Paulo.
- **Não semear SQLite local** com dados reais; migração de dados roda só como migration/seed function.
- Comando de teste: `uv run python manage.py test intranet`. NÃO introduzir pytest.
- Migrations: gerar em sequência limpa; rodar `makemigrations --check` antes de considerar a task pronta.
- Permissão de toda a área: `@menu_required("tarefas")` (reusa `intranet/permissions.py`).
- Migração de dados é **não-destrutiva**: não apaga o modelo `Task` nem seus registros.
- Status: paleta sóbria — `todo`→`#6b7280`, `doing`→`#f0c300`, `done`→`#3f7d5c` (`done.is_done=True`).

## Review Focus

- **Slug de board colidindo** (dois boards com o mesmo nome) → `Board.save()` gera slug único. → Task 1.
- **`Item.status_key` órfão** (label removido/ausente no board) → render usa fallback cinza "Sem status", não quebra. → Task 3.
- **`item_cell_update` com `field` fora da allowlist** → ignora/400, nunca faz `setattr` arbitrário. → Task 3.
- **`item_move` com item/grupo de outro board ou id inválido** → 400, sem mover entre boards. → Task 4.
- **Endpoints de item sem `menu_tarefas`** (não só as páginas de board) → 403. → Task 3.

---

### Task 1: Modelos + migração de dados

**Files:**
- Modify: `intranet/models.py` (append dos novos modelos)
- Create: `intranet/migrations/0005_board_group_item.py` (schema, via makemigrations)
- Create: `intranet/migrations/0006_seed_default_board.py` (data migration que chama o seed)
- Modify: `intranet/tests.py` (nova classe `BoardModelTests`)

**Interfaces:**
- Produces:
  - `Board(name, slug, description, color='#f0c300', related_project FK core.Project null, related_event FK core.Event null, order=0, archived=False, created_by FK user null, created_at)`; `Board.save()` preenche `slug` único a partir de `name`.
  - `StatusLabel(board FK related_name='status_labels', key SlugField, title, color, order=0, is_done=False)`; `unique_together=(board, key)`; `ordering=['order']`.
  - `Group(board FK related_name='groups', name, color='#9aa0a6', order=0)`; `ordering=['order']`.
  - `Item(board FK related_name='items', group FK related_name='items', name, description='', status_key SlugField blank, assignees M2M related_name='board_items', due_date null, priority CharField choices baixa/media/alta default 'media', related_project FK null, related_event FK null, order=0, created_by FK null, created_at, updated_at)`; `ordering=['order','-created_at']`.
  - `Update(item FK related_name='updates', author FK null, body, created_at)`; `ordering=['created_at']`.
  - `intranet/models.py::seed_default_board(apps)` — cria Board "Tarefas gerais" (slug `tarefas-gerais`), os 3 `StatusLabel` da paleta, um `Group` "Geral", e **um `Item` por `Task`** existente copiando `title→name`, `description`, `assignees`, `due_date`, `priority`, `status→status_key`, `related_event`, `related_project`, `order`, `created_by`, `created_at`. Idempotente: se já existe board com esse slug, não faz nada. Usa `apps.get_model` (seguro em migration).

- [ ] **Step 1: Escrever testes falhando** em `intranet/tests.py` (classe `BoardModelTests`):

```python
def test_board_slug_is_generated_and_unique(self):
    b1 = Board.objects.create(name="Projeto Maresias")
    b2 = Board.objects.create(name="Projeto Maresias")
    self.assertEqual(b1.slug, "projeto-maresias")
    self.assertNotEqual(b2.slug, b1.slug)        # sufixo p/ não colidir

def test_statuslabel_unique_per_board(self):
    b = Board.objects.create(name="Q")
    StatusLabel.objects.create(board=b, key="todo", title="A fazer", color="#6b7280")
    with self.assertRaises(IntegrityError):
        StatusLabel.objects.create(board=b, key="todo", title="Dup", color="#000000")

def test_seed_default_board_copies_tasks(self):
    u = User.objects.create_user("t1", password="x")
    t = Task.objects.create(title="Fazer X", priority="alta", status="doing", created_by=u)
    t.assignees.add(u)
    from django.apps import apps as global_apps
    seed_default_board(global_apps)
    board = Board.objects.get(slug="tarefas-gerais")
    self.assertEqual(board.status_labels.count(), 3)
    item = board.items.get(name="Fazer X")
    self.assertEqual(item.status_key, "doing")
    self.assertEqual(item.priority, "alta")
    self.assertIn(u, item.assignees.all())

def test_seed_is_idempotent(self):
    seed_default_board(apps); seed_default_board(apps)
    self.assertEqual(Board.objects.filter(slug="tarefas-gerais").count(), 1)
```
(imports no topo: `from django.db import IntegrityError`, `from django.apps import apps`, e `Board, StatusLabel, Group, Item, Update, seed_default_board` de `.models`.)

- [ ] **Step 2: Rodar e ver falhar** — `uv run python manage.py test intranet.tests.BoardModelTests` → ImportError/erros (modelos não existem).
- [ ] **Step 3: Implementar os modelos** em `intranet/models.py` com as assinaturas do bloco Interfaces. `Board.save()`: se `not self.slug`, `slugify(self.name)` e, havendo colisão, anexar `-2`, `-3`… até ser único.
- [ ] **Step 4: Implementar `seed_default_board(apps)`** em `intranet/models.py` conforme Interfaces.
- [ ] **Step 5: Gerar migrations** — `uv run python manage.py makemigrations intranet` (schema 0005). Criar a data migration 0006 que faz `migrations.RunPython(lambda apps, se: seed_default_board(apps), reverse_code=<remove board tarefas-gerais e filhos>)`.
- [ ] **Step 6: Checar e rodar** — `uv run python manage.py makemigrations --check --dry-run` (sem pendências) e `uv run python manage.py test intranet.tests.BoardModelTests` → PASS.
- [ ] **Step 7: Commit** — `git add intranet/models.py intranet/migrations/0005_*.py intranet/migrations/0006_*.py intranet/tests.py && git commit -m "feat(intranet): modelos do gerenciador de quadros + migracao dos Task"`

---

### Task 2: Quadros — listagem, criação e visão Tabela

**Files:**
- Modify: `intranet/views.py` (views de board), `intranet/urls.py` (rotas `quadros/`), `intranet/forms.py` (BoardForm), `intranet/templates/intranet/base_intranet.html:27` (link sidebar)
- Create: `intranet/templates/intranet/boards/list.html`, `boards/detail.html`, `boards/form.html`, `boards/_table.html`
- Modify: `intranet/tests.py` (classe `BoardViewTests`)

**Interfaces:**
- Consumes: `Board`, `StatusLabel`, `Group`, `Item` (Task 1); `@menu_required`.
- Produces URLs (namespace `intranet`): `boards_list` (`quadros/`), `board_create` (`quadros/novo/`), `board_edit` (`quadros/<slug>/editar/`), `board_detail` (`quadros/<slug>/`). `board_detail` renderiza a visão **Tabela** (`_table.html`): grupos → itens, com `status_labels` resolvidos (mapa key→label) via `prefetch_related('groups','items__assignees','status_labels')`. Novos boards recebem 3 StatusLabels padrão e um Group "Geral" no `board_create`.

- [ ] **Step 1: Testes falhando** (`BoardViewTests`):

```python
def setUp(self):
    self.manager = User.objects.create_user("m", password="x")
    IntranetAccess.objects.create(user=self.manager, is_manager=True)
    self.colab = User.objects.create_user("c", password="x")
    IntranetAccess.objects.create(user=self.colab, menu_tarefas=False)

def test_list_requires_tarefas_menu(self):
    self.client.force_login(self.colab)
    self.assertEqual(self.client.get(reverse("intranet:boards_list")).status_code, 403)

def test_manager_creates_board_with_defaults(self):
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:board_create"), {"name": "Escavação 2027"})
    self.assertEqual(r.status_code, 302)
    b = Board.objects.get(name="Escavação 2027")
    self.assertEqual(b.status_labels.count(), 3)
    self.assertEqual(b.groups.count(), 1)

def test_board_detail_lists_items(self):
    self.client.force_login(self.manager)
    b = Board.objects.create(name="Q"); g = Group.objects.create(board=b, name="Geral")
    Item.objects.create(board=b, group=g, name="Tarefa A")
    html = self.client.get(reverse("intranet:board_detail", args=[b.slug])).content.decode()
    self.assertIn("Tarefa A", html)
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python manage.py test intranet.tests.BoardViewTests` → NoReverseMatch.
- [ ] **Step 3: `BoardForm`** em `intranet/forms.py` (ModelForm de `Board`: fields `name`, `description`, `color`, `related_project`, `related_event`).
- [ ] **Step 4: Implementar views** `boards_list`, `board_create`, `board_edit`, `board_detail` em `intranet/views.py` (todas `@menu_required("tarefas")`). `board_create`: salva board, cria os 3 StatusLabels da paleta + Group "Geral", `messages.success`, redireciona a `board_detail`.
- [ ] **Step 5: Rotas** em `intranet/urls.py` (bloco `# Quadros`, antes de `# Conteúdo` p/ evitar colisão de slug).
- [ ] **Step 6: Templates** `boards/list.html` (cards no estilo da intranet + botão "Novo quadro"), `boards/form.html`, `boards/detail.html` (abas Tabela/Kanban no topo + `{% include 'boards/_table.html' %}`), `boards/_table.html` (grade por grupo; status como pílula colorida com fallback cinza "Sem status"). Incluir HTMX + Alpine via CDN em `{% block extra_js %}`/`extra_head` do detail.
- [ ] **Step 7: Sidebar** — em `base_intranet.html:27`, apontar o link `tarefas` para `intranet:boards_list` (mantém `key='tarefas'` e o gate `perms.tarefas`).
- [ ] **Step 8: Rodar** — `uv run python manage.py test intranet.tests.BoardViewTests` → PASS.
- [ ] **Step 9: Commit** — `feat(intranet): quadros (listagem, criacao, visao tabela) + link na sidebar`

---

### Task 3: Itens — criar, editar, excluir e edição inline de célula

**Files:**
- Modify: `intranet/views.py`, `intranet/urls.py`, `intranet/forms.py` (ItemForm)
- Create: `intranet/templates/intranet/boards/_row.html`, `boards/_cell.html`, `boards/item_form.html`
- Modify: `intranet/tests.py` (classe `ItemViewTests`)

**Interfaces:**
- Consumes: `Board`, `Group`, `Item`, `StatusLabel` (Task 1); `board_detail` (Task 2).
- Produces URLs: `item_create` (`itens/novo/`, POST: `board`, `group`, `name`), `item_edit` (`itens/<pk>/editar/`), `item_delete` (`itens/<pk>/excluir/`, POST), `item_cell_update` (`itens/<pk>/celula/`, POST: `field`, valor). `item_cell_update` só aceita `field ∈ {name, status_key, due_date, priority, description, assignees}`; field inválido → 400; devolve o fragmento `_cell.html` renderizado. `status_key` inválido p/ o board → 400.

- [ ] **Step 1: Testes falhando** (`ItemViewTests`): criar item entra no grupo; `item_cell_update` muda só o campo alvo e devolve 200; `field` fora da allowlist → 400; sem `menu_tarefas` → 403; `status_key` inexistente no board → 400.

```python
def test_create_item_in_group(self):
    self.client.force_login(self.manager)
    self.client.post(reverse("intranet:item_create"), {"board": self.b.pk, "group": self.g.pk, "name": "Nova"})
    self.assertTrue(Item.objects.filter(group=self.g, name="Nova").exists())

def test_cell_update_changes_single_field(self):
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                         {"field": "priority", "value": "alta"})
    self.assertEqual(r.status_code, 200); self.item.refresh_from_db()
    self.assertEqual(self.item.priority, "alta")

def test_cell_update_rejects_unknown_field(self):
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                         {"field": "is_superuser", "value": "1"})
    self.assertEqual(r.status_code, 400)

def test_item_endpoints_require_tarefas_menu(self):
    self.client.force_login(self.colab)
    self.assertEqual(self.client.post(reverse("intranet:item_create"),
                     {"board": self.b.pk, "group": self.g.pk, "name": "X"}).status_code, 403)

def test_cell_update_rejects_unknown_status(self):
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                         {"field": "status_key", "value": "inexistente"})
    self.assertEqual(r.status_code, 400)
```

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: `ItemForm`** (fields `name`, `description`, `group`, `status_key`, `assignees`, `due_date`, `priority`, `related_project`, `related_event`).
- [ ] **Step 4: Views** `item_create`, `item_edit`, `item_delete`, `item_cell_update` (`@menu_required("tarefas")`). Allowlist de `field` + validação de `status_key` contra `item.board.status_labels`.
- [ ] **Step 5: Rotas** `itens/...` em `urls.py`.
- [ ] **Step 6: Templates** `_row.html`, `_cell.html` (popover Alpine + `hx-post` p/ `item_cell_update`), `item_form.html`. Linha "+ Adicionar item" no rodapé do grupo (`hx-post` p/ `item_create`).
- [ ] **Step 7: Rodar** → PASS.
- [ ] **Step 8: Commit** — `feat(intranet): itens (CRUD + edicao inline de celula via HTMX)`

---

### Task 4: Visão Kanban + mover (drag-drop)

**Files:**
- Modify: `intranet/views.py`, `intranet/urls.py`
- Create: `intranet/templates/intranet/boards/kanban.html`, `boards/_card.html`
- Modify: `intranet/tests.py` (classe `KanbanMoveTests`)

**Interfaces:**
- Consumes: `Board`, `Item`, `StatusLabel`; `board_detail` (abas). Molde: `task_move` (`intranet/views.py:236`).
- Produces URLs: `board_kanban` (`quadros/<slug>/kanban/`) — colunas = `status_labels` do board, cards = itens agrupados por `status_key`; `item_move` (`itens/mover/`, POST JSON `{item_id, status_key?, group_id?, ordered_ids:[...]}`). Valida que item e grupo/status pertencem ao **mesmo board**; payload inválido ou cross-board → 400.

- [ ] **Step 1: Testes falhando** (`KanbanMoveTests`): kanban agrupa por status; `item_move` muda `status_key` e reordena; mover item p/ status de outro board → 400; ids inválidos → 400.

```python
def test_move_changes_status_and_order(self):
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:item_move"),
        data=json.dumps({"item_id": self.i1.pk, "status_key": "doing", "ordered_ids": [self.i1.pk]}),
        content_type="application/json")
    self.assertEqual(r.status_code, 200); self.i1.refresh_from_db()
    self.assertEqual(self.i1.status_key, "doing")

def test_move_rejects_foreign_status(self):
    other = Board.objects.create(name="Outro")
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:item_move"),
        data=json.dumps({"item_id": self.i1.pk, "status_key": "zzz", "ordered_ids": [self.i1.pk]}),
        content_type="application/json")
    self.assertEqual(r.status_code, 400)
```

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: View `board_kanban`** + **`item_move`** (`@menu_required("tarefas")`, `@require_POST`), validando mesmo-board, dentro de `transaction.atomic()`.
- [ ] **Step 4: Rotas.**
- [ ] **Step 5: Templates** `kanban.html` + `_card.html`; JS de drag-drop (SortableJS via CDN ou vanilla) postando em `item_move`.
- [ ] **Step 6: Rodar** → PASS.
- [ ] **Step 7: Commit** — `feat(intranet): visao kanban + mover itens (drag-drop)`

---

### Task 5: Comentários por item (Updates)

**Files:**
- Modify: `intranet/views.py`, `intranet/urls.py`
- Create: `intranet/templates/intranet/boards/_updates.html`
- Modify: `intranet/tests.py` (classe `ItemUpdatesTests`)

**Interfaces:**
- Consumes: `Item`, `Update` (Task 1).
- Produces URL: `item_updates` (`itens/<pk>/updates/`) — GET lista a thread (fragmento `_updates.html`), POST cria um `Update` (`author=request.user`, `body` do POST) e devolve a thread atualizada. `@menu_required("tarefas")`.

- [ ] **Step 1: Testes falhando** (`ItemUpdatesTests`): POST cria update com autor = usuário logado e aparece na listagem; GET lista em ordem cronológica.

```python
def test_post_update_creates_and_lists(self):
    self.client.force_login(self.manager)
    r = self.client.post(reverse("intranet:item_updates", args=[self.item.pk]), {"body": "Primeiro comentário"})
    self.assertEqual(r.status_code, 200)
    self.assertEqual(self.item.updates.count(), 1)
    self.assertEqual(self.item.updates.first().author, self.manager)
    self.assertContains(r, "Primeiro comentário")
```

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: View `item_updates`** (GET lista, POST cria).
- [ ] **Step 4: Rota + template** `_updates.html` (lista + form `hx-post`); botão de abrir updates no `_row.html`/`_card.html`.
- [ ] **Step 5: Rodar** `uv run python manage.py test intranet` (suite inteira) → PASS.
- [ ] **Step 6: Commit** — `feat(intranet): comentarios (updates) por item`
