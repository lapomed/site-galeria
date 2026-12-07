# Pesquisa — Gerenciador de Tarefas/Projetos estilo Monday.com na Intranet LAPOMED

> Pesquisa técnica + plano de arquitetura. Objetivo: construir, **dentro da intranet LAPOMED**,
> um gerenciador de tarefas/projetos no estilo **Monday.com**, porém com a **identidade visual da
> intranet** (sidebar escuro, Cinzel/Lato, `lapomed-gold`). Documento de referência — ainda **não é**
> especificação final nem implementação.

Data: 2026-11-30 · Autor: sessão Claude Code · Status: pesquisa para decisão

---

## 1. Objetivo

Trocar o kanban simples de "Tarefas" que já existe na intranet por um **gerenciador no estilo Monday**:
quadros com grupos, linhas (itens), **colunas configuráveis** (status colorido, responsáveis, datas,
timeline, números, dropdown…) e **várias visões** (tabela, kanban, timeline/gantt, calendário).
Visual 100% LAPOMED — clonamos o **conceito/UX** do Monday, não a marca nem as cores dele.

---

## 2. Como o Monday.com funciona (o que vale clonar)

### 2.1 Hierarquia / modelo de dados
O Monday organiza tudo numa hierarquia: **Workspace → Board (quadro) → Group (grupo) → Item (linha) → Subitem**.
Um board é composto por quatro peças: **Grupos, Colunas, Itens e Subitens**. As colunas valem para
**todos os itens e grupos** do board (a coluna é do board, o valor é da célula do item). Subitens podem
ter colunas próprias; boards "multi-level" novos suportam vários níveis (até ~5) de subitens.
([hierarquia](https://support.monday.com/hc/en-us/articles/7278527605906-Understanding-monday-com-s-structural-hierarchy), [basics of a board](https://support.monday.com/hc/en-us/articles/115005317249), [multi-level boards](https://developer.monday.com/api-reference/docs/working-with-multi-level-boards))

O ponto-chave do clone: a **célula** (valor de um item numa coluna) é genérica — cada tipo de coluna
guarda um formato de valor diferente. É isso que dá a flexibilidade "planilha turbinada".

### 2.2 Tipos de coluna (o coração do Monday)
Cada board escolhe suas colunas. As principais ([referência de colunas](https://developer.monday.com/api-reference/docs/column-types-reference), [tipos disponíveis](https://support.monday.com/hc/en-us/articles/115005310285)):

| Coluna | O que guarda | Clone LAPOMED (MVP?) |
|---|---|---|
| **Status** | Rótulo colorido de um conjunto configurável (ex.: A fazer / Fazendo / Concluído) | ✅ MVP |
| **People / Owner** | Lista de pessoas (e/ou times) | ✅ MVP |
| **Date** | Data única, com lembrete de prazo | ✅ MVP |
| **Timeline** | Intervalo (início→fim) — base do Gantt | 🔶 Fase 2 |
| **Numbers** | Valor numérico (soma no rodapé do grupo) | 🔶 Fase 2 |
| **Dropdown** | Múltipla escolha de opções predefinidas | 🔶 Fase 2 |
| **Text / Long text** | Texto curto/longo | ✅ MVP |
| **Checkbox** | Booleano | 🔶 Fase 2 |
| **Tags / Priority / Rating / Link / Phone** | variados | 🔶 Fase 2/3 |
| **Files** | Anexos | 🔶 Fase 3 (reusa o Repositório/B2) |
| **Formula / Dependency / Rollup** | Calculadas / dependências / somatório de filhos | 🔴 Fase 3+ |

### 2.3 Visões (mesmos dados, jeitos diferentes de ver)
O Monday tem 15+ visões; as essenciais ([features](https://zapier.com/blog/monday-com-features/), [product features](https://monday.com/projects/product-features)):
- **Tabela (Main)** — grade estilo planilha, células editáveis inline, agrupada por Grupo, com somatório no rodapé.
- **Kanban** — cards arrastáveis, colunas = valores de uma coluna de Status.
- **Timeline / Gantt** — barras no tempo (usa coluna Timeline), com dependências/milestones no Monday pago.
- **Calendário** — itens distribuídos por data.
- **Dashboard** — widgets (gráficos, números, carga de trabalho). O Monday cita 15–30+ widgets.

### 2.4 Automações, colaboração e extras
- **Automações** no-code por receitas **gatilho → condição → ação** (ex.: "quando status vira Concluído, notificar X").
- **Updates** por item: thread de comentários/atualizações + log de atividade (quem mudou o quê).
- **Dashboards** com widgets; **formulários** que criam itens; **integrações**; menção `@pessoa`; permissões por board.
- Muita coisa é **gated por plano** (timeline/gantt, automações, etc.) — para nós isso é só um guia de priorização.

---

## 3. O que a intranet LAPOMED **já tem** (ponto de partida)

A intranet é um app Django real (`intranet/`, rotas em `/intranet/`), com:
- **Layout próprio** (`intranet/templates/intranet/base_intranet.html`): sidebar escuro `#0b0b0b`,
  marca `LAPOMED` em `lapomed-gold`, fontes **Cinzel** (serif) + **Lato** (sans), Tailwind + DaisyUI,
  header branco fixo. **Essa é a "cara" que o gerenciador vai herdar.**
- **Controle de acesso** (`intranet/permissions.py`): `IntranetAccess` 1-pra-1 com o usuário,
  `is_manager`, e flags de menu — inclusive **`menu_tarefas`**. Decorator `@intranet_required`.
- **Módulo de Tarefas já existente** — um **kanban simples**:
  - Modelo `Task` (`intranet/models.py`): `title`, `description`, `assignees` (M2M user),
    `due_date`, `priority` (baixa/média/alta), `status` **fixo** (todo/doing/done),
    `related_event`/`related_project` (FK pro site), `order`, `created_by`.
  - Views: `tasks_board` (3 colunas), `task_form`, `task_delete`, `task_move` (drag-drop já funciona).
  - Template `tasks/board.html`: cards brancos, pílulas de prioridade coloridas, avatares com inicial.

**Conclusão:** não começamos do zero. O gerenciador Monday-style é a **evolução natural** desse módulo.
O `Task` atual vira um caso particular (um board com colunas fixas). Precisamos migrar os dados.

### Gap: hoje × Monday
| Capacidade | Intranet hoje | Monday-style (alvo) |
|---|---|---|
| Vários quadros | ❌ (uma lista única) | ✅ Board por projeto/equipe |
| Grupos dentro do quadro | ❌ | ✅ |
| Colunas configuráveis | ❌ (campos fixos) | ✅ status/people/date/timeline/… |
| Status customizável (rótulos+cores) | ❌ (3 fixos) | ✅ por coluna |
| Visões múltiplas | 🔶 só kanban | ✅ tabela/kanban/timeline/calendário |
| Subitens | ❌ | 🔶 fase 2 |
| Comentários/atividade por item | ❌ | ✅ |
| Automações | ❌ | 🔴 fase 3 |

---

## 4. Proposta de arquitetura (Django)

### 4.1 Modelo de dados — padrão "colunas flexíveis" (como o Monday)
O truque do Monday é **coluna definida no board + valor guardado por célula**. Em Django, o caminho
é um **EAV leve** (Entity–Attribute–Value) com o valor em `JSONField`:

```
Board        (quadro)   → name, slug, description, color, owner, created_at, archived
 └ Group     (grupo)    → board FK, name, color, order
     └ Item  (linha)    → group FK, board FK, name, order, created_by, created_at
         └ Item (subitem, self-FK parent) [fase 2]
Column       (coluna)   → board FK, key, title, type, order, settings(JSON), width
Cell         (célula)   → item FK, column FK, value(JSON)   # unique(item, column)
Update       (comentário)→ item FK, author, body, created_at   # thread + log
```

- `Column.type` ∈ {status, people, date, timeline, number, text, longtext, dropdown, checkbox, …}.
- `Column.settings` guarda, p.ex., os **rótulos+cores** do status, ou as opções do dropdown.
- `Cell.value` guarda o valor no formato do tipo (status→label id; people→[user ids]; date→ISO;
  timeline→{start,end}; number→n; text→str). Para People, dá pra usar M2M dedicada por performance.

**Alternativa híbrida (recomendada p/ MVP):** manter os campos mais usados como **colunas reais**
no `Item` (status, assignees, due_date) e usar EAV só para colunas extras. Menos flexível, muito
mais simples de consultar/ordenar/filtrar no começo. Decidir isso no brainstorming (ver §8).

### 4.2 Visões (render)
Mesmo backend, 4 templates:
- **Tabela**: grade por grupo, 1 linha por item, célula editável inline.
- **Kanban**: reaproveita o drag-drop que **já existe**; colunas = labels de uma coluna Status.
- **Timeline/Gantt**: barras a partir da coluna Timeline (fase 2) — lib leve (ex.: Frappe Gantt) ou SVG próprio.
- **Calendário**: já existe um `calendar`/`calendar_feed` na intranet pra reusar a ideia.

### 4.3 Interatividade — **HTMX + Alpine.js** (recomendado)
O Monday é muito "editar inline sem recarregar". Para manter o stack Django + Tailwind sem virar um SPA:
- **HTMX** para editar célula / mover card / adicionar item com requests parciais (server-rendered).
- **Alpine.js** para estados de UI (dropdown de status, popovers, seleção de pessoas).
- Drag-drop: estender o JS vanilla atual (ou SortableJS) e postar via HTMX (`task_move` já é o molde).

Evita React/SPA, que seria over-engineering para o tamanho da equipe e o padrão do projeto.

---

## 5. A "cara LAPOMED" (design system aplicado)

Clonamos o **layout e a UX** do Monday, com o visual da intranet — **sem** copiar cores/branding do Monday:
- **Herdar `base_intranet.html`**: sidebar escuro, header Cinzel, acento `lapomed-gold (#f0c300)`, corpo Lato.
- **Status** como pílulas coloridas (o padrão já usado nas pílulas de prioridade), com cor por rótulo
  configurável — paleta sóbria combinando com o dourado (evitar o arco-íris saturado do Monday).
- **Grade de tabela**: linhas finas, cabeçalho Cinzel, hover suave, pílulas e avatares com inicial (já existem).
- **Troca de visão**: abas no topo (Tabela · Kanban · Timeline · Calendário), estilo das abas já usadas no site.
- Densidade informacional alta como no Monday, mas tipografia/charme LAPOMED.

---

## 6. Escopo em fases

**Fase 1 — MVP (fundação usável):**
- `Board` + `Group` + `Item` + `Update` (comentários).
- Conjunto **fixo** de colunas embutidas: Status (rótulos+cores configuráveis por board), Responsáveis,
  Prazo (Date), Prioridade, Texto.
- Visões **Tabela** e **Kanban** (kanban reusa o drag-drop atual).
- **Migração** do `Task` atual → um board padrão "Tarefas gerais" (status/prioridade viram colunas).
- Permissão via `menu_tarefas`/`IntranetAccess` (já existe).

**Fase 2 — "vira Monday":**
- Colunas **configuráveis** (adicionar/remover/reordenar; status/dropdown com rótulos e cores próprios).
- Colunas **Timeline** + **Número** + **Checkbox**; **visão Timeline/Gantt** e **Calendário**.
- **Subitens**; filtros/ordenção; **visões salvas** por board.

**Fase 3 — avançado:**
- **Automações** (receitas gatilho→condição→ação) e notificações/menções.
- **Dashboards** com widgets; coluna **Files** (reusando o Repositório/B2); formulários que criam itens.

---

## 7. Riscos e pontos de atenção
- **Escopo:** o Monday é gigante. Sem fasear, não entrega. O MVP precisa ser pequeno e usável.
- **EAV × simplicidade:** colunas 100% flexíveis custam consultas/filtros/ordenção mais complexos e
  risco de N+1 (mitigar com `prefetch_related` das células). Híbrido no MVP reduz esse risco.
- **Migração de dados:** os `Task` existentes em produção precisam virar itens sem perda (migration dedicada).
- **Deploy:** novas migrations — cuidar do histórico (há notas de drift/múltiplos leaves de migration no projeto).
- **Performance do board:** limitar itens por board e paginar/virtualizar visão de tabela se crescer.

---

## 8. Decisões a confirmar (antes de especificar)
1. **Modelo:** EAV puro (flexível, + complexo) **ou** híbrido (colunas fixas no MVP, EAV depois)? → recomendo **híbrido**.
2. **Granularidade de board:** 1 board por **projeto** do site? por **equipe**? ambos (board livre)?
3. **Integração com o site:** itens continuam podendo referenciar `Project`/`Event` (como o `Task` hoje)?
4. **Visões do MVP:** Tabela + Kanban bastam para a fase 1? (recomendo sim)
5. **Interatividade:** topo HTMX+Alpine (recomendado) ou aceitar recarregar página no MVP?
6. **Permissões:** acesso por board (quem vê qual quadro) já na fase 1, ou só `menu_tarefas` global no começo?

---

## 9. Próximos passos sugeridos
1. Você responde as decisões do §8 (ou eu assumo os recomendados).
2. Rodamos o **brainstorming** para fechar o escopo do MVP e virar **spec**.
3. Spec → **plano de implementação** (writing-plans) → execução em branch `feat/intranet-gerenciador`
   (ou evoluindo `feat/intranet`), com TDD onde couber.

---

### Fontes
- [monday.com — Understanding the structural hierarchy](https://support.monday.com/hc/en-us/articles/7278527605906-Understanding-monday-com-s-structural-hierarchy)
- [monday.com — The basics of a board](https://support.monday.com/hc/en-us/articles/115005317249)
- [monday.com developer — Working with multi-level boards](https://developer.monday.com/api-reference/docs/working-with-multi-level-boards)
- [monday.com developer — Column types reference](https://developer.monday.com/api-reference/docs/column-types-reference)
- [monday.com — Available column types](https://support.monday.com/hc/en-us/articles/115005310285)
- [Zapier — monday.com features](https://zapier.com/blog/monday-com-features/)
- [monday.com — Product features](https://monday.com/projects/product-features)
