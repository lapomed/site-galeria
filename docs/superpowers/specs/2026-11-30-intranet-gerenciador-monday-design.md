# Gerenciador de Tarefas/Projetos (estilo Monday) — Spec de Design

> Especificação de design para implementar, dentro da intranet LAPOMED, um gerenciador de
> tarefas/projetos no estilo **Monday.com**, com a identidade visual da intranet.
> Pesquisa de base: [`docs/PESQUISA_GERENCIADOR_MONDAY_INTRANET.md`](../../PESQUISA_GERENCIADOR_MONDAY_INTRANET.md).

Data: 2026-11-30 · Status: design aprovado (defaults recomendados) · Branch alvo: `feat/intranet-gerenciador`

---

## 1. Objetivo

Substituir o kanban simples de "Tarefas" da intranet por um **gerenciador de quadros estilo Monday**:
quadros (boards) com grupos, linhas (itens), status configurável por quadro e **duas visões** (Tabela e
Kanban) na v1 — arquitetado para crescer até colunas flexíveis, Timeline/Gantt, Calendário e automações
**sem reescrever o núcleo**. Visual 100% LAPOMED (sidebar escuro, Cinzel/Lato, `lapomed-gold`); clonamos a
UX do Monday, não a marca.

**Estrela do norte:** chegar à "versão top" Monday-style. A v1 é a fundação usável; cada fase seguinte
é aditiva.

## 2. Decisões travadas (v1)

1. **Modelo híbrido.** Colunas da v1 são um conjunto **fixo** de campos reais no `Item` (performáticos,
   fáceis de filtrar/ordenar). O **Status** é configurável por quadro (rótulos + cores). A infraestrutura
   de **colunas arbitrárias** (`Column`/`Cell` EAV) é especificada aqui mas só implementada na Fase 2 —
   aditiva, sem migração destrutiva.
2. **Board livre.** O usuário cria quantos quadros quiser. Cada quadro pode, opcionalmente, referenciar um
   `Project` e/ou `Event` do site.
3. **Integração com o site.** Além do vínculo do quadro, cada `Item` mantém FK **opcional** para
   `core.Project` e `core.Event` (preserva o que o `Task` atual já faz).
4. **Visões v1:** Tabela + Kanban. (Timeline/Gantt e Calendário na Fase 2.)
5. **Interatividade:** HTMX + Alpine.js. Edição inline e drag-drop por requests parciais server-rendered;
   nada de SPA/React.
6. **Permissões v1:** quem tem `IntranetAccess.menu_tarefas` (ou `is_manager`/superuser) vê e edita todos os
   quadros. ACL por quadro (quem vê qual board) fica para a Fase 2.

## 3. Ponto de partida (o que já existe)

- App `intranet/` em `/intranet/`, com layout próprio `base_intranet.html` (sidebar `#0b0b0b`, marca
  `lapomed-gold`, Cinzel/Lato, Tailwind + DaisyUI).
- `IntranetAccess` com flag `menu_tarefas` e decorator `@intranet_required`.
- Módulo **Tarefas** atual: modelo `Task` (campos em `intranet/models.py:72`), views `tasks_board`,
  `task_form`, `task_delete`, `task_move` (drag-drop já funciona), template `tasks/board.html`.

O `Task` atual vira um caso particular: um quadro padrão com colunas fixas. **Precisa migrar os dados sem
perda** (produção pode ter `Task`s cadastrados).

## 4. Modelo de dados (v1)

Novos modelos em `intranet/models.py`. Campos essenciais:

```
Board
  name           CharField(200)
  slug           SlugField(unique)            # gerado de name
  description    TextField(blank)
  color          CharField(7, default '#f0c300')   # acento do quadro (hex)
  related_project FK core.Project (SET_NULL, null, blank)
  related_event   FK core.Event   (SET_NULL, null, blank)
  order          IntegerField(default 0)
  archived       BooleanField(default False)
  created_by     FK user (SET_NULL, null)
  created_at     DateTimeField(auto_now_add)
  # Meta.ordering = ['order', 'name']

StatusLabel                         # rótulos de status configuráveis POR quadro
  board          FK Board (CASCADE, related_name='status_labels')
  key            SlugField          # estável; usado como valor em Item.status_key
  title          CharField(60)      # ex. "A fazer"
  color          CharField(7)       # hex da pílula
  order          IntegerField(default 0)
  is_done        BooleanField(default False)   # marca a coluna "concluído" (métricas/automação futura)
  # unique_together = (board, key); Meta.ordering = ['order']

Group
  board          FK Board (CASCADE, related_name='groups')
  name           CharField(200)
  color          CharField(7, default '#9aa0a6')
  order          IntegerField(default 0)
  # Meta.ordering = ['order']

Item
  board          FK Board (CASCADE, related_name='items')   # desnormalizado p/ query simples
  group          FK Group (CASCADE, related_name='items')
  name           CharField(200)
  description    TextField(blank)
  status_key     SlugField(blank)   # referencia StatusLabel.key do mesmo board (não FK: estável na migração)
  assignees      M2M user (blank, related_name='board_items')
  due_date       DateField(null, blank)
  priority       CharField(10, choices baixa/media/alta, default 'media')
  related_project FK core.Project (SET_NULL, null, blank)
  related_event   FK core.Event   (SET_NULL, null, blank)
  order          IntegerField(default 0)      # ordem dentro do grupo/coluna
  created_by     FK user (SET_NULL, null)
  created_at     DateTimeField(auto_now_add)
  updated_at     DateTimeField(auto_now)
  # Meta.ordering = ['order', '-created_at']

Update                              # thread de comentários/atividade por item
  item           FK Item (CASCADE, related_name='updates')
  author         FK user (SET_NULL, null)
  body           TextField
  created_at     DateTimeField(auto_now_add)
  # Meta.ordering = ['created_at']
```

Notas:
- `status_key` é string (não FK) de propósito: a migração de `Task.status` → `status_key` fica trivial e o
  valor sobrevive mesmo se um `StatusLabel` for recriado. A resolução label↔cor é feita no quadro via
  `prefetch` dos `status_labels`.
- `priority` continua fixo na v1 (mesmo conjunto do `Task`). Vira coluna configurável na Fase 2 se preciso.

### 4.1 Extensão Fase 2 (especificada, NÃO implementada na v1)

```
Column   board FK, key, title, type{status,people,date,timeline,number,text,longtext,dropdown,checkbox,...},
         order, settings(JSON), width
Cell     item FK, column FK, value(JSON)   # unique(item, column)
```
Os campos fixos da v1 (status/assignees/due_date/priority) permanecem; `Column`/`Cell` cobrem **colunas
extras** adicionadas pelo usuário. Nenhuma migração destrói os campos fixos.

## 5. Migração de dados

Data migration dedicada (`intranet/migrations/`):
1. Cria um `Board` padrão **"Tarefas gerais"** (slug `tarefas-gerais`, `created_by` = primeiro superuser/`None`).
2. Cria 3 `StatusLabel` nesse board espelhando `Task.STATUS_CHOICES`:
   `todo`→"A fazer", `doing`→"Fazendo", `done`→"Concluído" (`done.is_done=True`), com cores da paleta sóbria.
3. Cria 1 `Group` "Geral".
4. Para cada `Task` existente: cria um `Item` no grupo, copiando `title→name`, `description`, `assignees`,
   `due_date`, `priority`, `status→status_key`, `related_event`, `related_project`, `order`, `created_by`,
   `created_at`.
5. **Não apaga** o modelo `Task` nesta migração (reversibilidade/segurança). Remoção do `Task` legado é um
   passo posterior, após validar em produção.

Reverse migration: remove o board "Tarefas gerais" e seus filhos (os `Task` originais permanecem intactos).

## 6. Rotas, views e templates (v1)

`app_name = "intranet"`, sob `/intranet/`. Novo namespace de URLs (ex. `/intranet/quadros/`):

| Rota | View | O quê |
|---|---|---|
| `/intranet/quadros/` | `boards_list` | lista de quadros (cards) + criar quadro |
| `/intranet/quadros/<slug>/` | `board_detail` | abre o quadro na visão padrão (Tabela); abas Tabela/Kanban |
| `/intranet/quadros/<slug>/kanban/` | `board_kanban` | visão Kanban (reusa drag-drop atual) |
| `/intranet/quadros/novo/` | `board_form` | criar/editar quadro |
| `/intranet/quadros/<slug>/grupos/...` | `group_*` | criar/renomear/reordenar grupos (HTMX) |
| `/intranet/itens/novo/` · `/intranet/itens/<id>/...` | `item_*` | criar/editar/mover/excluir item (HTMX parcial) |
| `/intranet/itens/<id>/celula/` | `item_cell_update` | edição inline de 1 campo (status/assignees/date/prioridade/texto) |
| `/intranet/itens/<id>/updates/` | `item_updates` | thread de comentários (listar + postar) |

- Views protegidas por `@intranet_required` + checagem `menu_tarefas`.
- Respostas HTMX retornam **fragmentos** (`templates/intranet/boards/_*.html`), não páginas inteiras.
- Templates herdam `base_intranet.html`. Abas de visão no topo no estilo já usado no site.

## 7. A "cara LAPOMED"

- Status = pílula colorida (padrão já usado nas pílulas de prioridade), cor vinda de `StatusLabel.color`.
- Grade de Tabela: linhas finas, cabeçalho Cinzel, hover suave; avatares com inicial (já existem).
- Paleta de status **sóbria** combinando com o dourado (sem arco-íris saturado do Monday).
- Abas: Tabela · Kanban (· Timeline · Calendário cinza/"em breve" na Fase 2).

## 8. Interatividade (HTMX + Alpine)

- Incluir HTMX + Alpine via CDN no `base_intranet.html` (ou só no bloco de quadros) — confirmar no plano.
- Edição de célula: clique → popover Alpine → `hx-post` no `item_cell_update` → troca a célula pelo
  fragmento renderizado.
- Mover card/linha: drag-drop (vanilla atual ou SortableJS) → `hx-post` no `item_move` (molde = `task_move`).
- Criar item inline no rodapé do grupo (linha "+ Adicionar item").

## 9. Testes (TDD)

Suite nova em `intranet/tests/` (o projeto não tem suite hoje — criar a pasta e `pytest`/`manage.py test`).
Cobertura mínima da v1:
- **Modelos:** criação de Board gera slug único; `StatusLabel.unique_together`; ordenação de Group/Item.
- **Migração:** a data migration cria board+labels+group e 1 Item por Task, copiando os campos; é reversível.
- **Views/permissão:** sem `menu_tarefas` → 403/redirect; com acesso → 200; criar item entra no grupo certo;
  `item_cell_update` muda só o campo alvo e devolve o fragmento; `item_move` reordena/realoca.
- **Render:** board_detail lista grupos/itens com a cor de status resolvida; kanban agrupa por `status_key`.

## 10. Fora de escopo da v1 (roadmap até "versão top")

- **Fase 2:** colunas configuráveis (`Column`/`Cell`); Timeline/Number/Checkbox; visões Timeline/Gantt e
  Calendário; subitens; filtros/ordenção; visões salvas; **ACL por quadro**.
- **Fase 3:** automações (gatilho→condição→ação); notificações/menções; dashboards com widgets; coluna
  **Files** (reusa Repositório/B2); formulários que criam itens.

## 11. Riscos

- **Escopo** — manter a v1 pequena; não deixar Fase 2 vazar para a v1.
- **Migração em produção** — `Task`s reais; migration reversível e **não destrutiva** (não apaga `Task`).
- **Migrations/deploy** — projeto tem histórico de drift e múltiplos leaves; gerar as migrations numa
  sequência limpa e conferir `makemigrations --check` antes do deploy.
- **N+1 no board** — `prefetch_related` de `groups`, `items`, `assignees`, `status_labels`.
- **HTMX/Alpine via CDN** — confere CSP/offline; se incomodar, servir como estático.

## 12. Próximos passos

1. Você revisa esta spec.
2. `writing-plans` → plano de implementação task-a-task (TDD) na branch `feat/intranet-gerenciador`.
3. Execução → migração validada em produção → (depois) remover `Task` legado.
