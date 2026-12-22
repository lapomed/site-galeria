# Widgets estilo app no painel (relógio analógico, calculadora, Notes)

**Data:** 2026-12-22 · **Status:** aprovado (decisões via AskUserQuestion nesta sessão)

## Intenção / porquê
O painel da intranet (`/intranet/`) é estilo Apple/iCloud. O usuário quer 3 widgets
novos que se comportam como apps do iPhone (ref.: print da home do iOS):
- **Relógio analógico** (igual o widget Clock do iOS) — só mostra a hora.
- **Calculadora** — card vira uma mini-calculadora; clicar abre uma calculadora
  cheia num modal, funcional, "como se fosse um aplicativo".
- **Notes** — bloco de notas completo estilo Apple Notes; clicar abre o app num modal.

## Decisões (aprovadas)
- **Notes = completo**: várias notas por usuário, busca, fixar nota, checklists
  (lista marcável), autosave, lixeira (soft delete + restaurar + excluir definitivo).
- **Notas rápidas**: mantido. Integração: no app de Notes dá pra **marcar uma nota
  para aparecer também no widget "Notas rápidas"** (`show_in_quick`). O widget de
  notas rápidas passa a listar as notas marcadas + manter o rascunho livre (QuickNote).
- Relógio analógico é widget **novo**, ao lado do digital já existente.
- Calculadora e Notes abrem em **modal** sobre o painel (não há modal hoje; criar).

## Não-objetivos
- Pastas/compartilhamento de notas; rich text (negrito/imagens). Checklist é por linha.
- Sincronização externa, histórico de versões.
- Trocar o relógio digital existente.

## Arquitetura
- **CORE_WIDGETS** ganha `relogio-analogico` (sm), `calculadora` (sm), `notes` (md).
  Entram automaticamente no catálogo "Adicionar widget" (via `_dashboard_known_keys`).
- **Modelo `Note`** (intranet): user FK, title, body, pinned, show_in_quick,
  trashed_at (lixeira), created_at, updated_at. Ordering: -pinned, -updated_at, -id.
  Checklists = linhas `- [ ] `/`- [x] ` no body, renderizadas como checkbox no app
  (toggle reescreve a linha + autosave). Sem estrutura extra no banco.
- **Endpoints JSON** (user-scoped, @intranet_required):
  - GET `painel/notes/dados/` → lista (ativas + lixeira, com flag `trashed`).
  - POST `painel/notes/criar/` → cria nota vazia, retorna id.
  - POST `painel/notes/<pk>/salvar/` → autosave {title, body}.
  - POST `painel/notes/<pk>/flag/` → alterna pinned e/ou quick.
  - POST `painel/notes/<pk>/lixeira/` · `/restaurar/` · `/excluir/`.
- **dashboard view**: passa `notes_recent` (tile do widget) e `quick_pinned`
  (widget Notas rápidas).
- **Templates**: `w_relogio-analogico.html`, `w_calculadora.html`, `w_notes.html`;
  `w_notas.html` atualizado; modais de calc e notes em `dashboard.html`.
- **CSS/JS**: `<style>` próprio (`.clk-*`, `.calc-*`, `.nt-*`) — gotcha Tailwind da
  intranet (classes dinâmicas não são escaneadas). Clique em `[data-openapp]` abre o
  modal, exceto em modo "Editar painel".

## Abordagens consideradas
- **Checklist como JSON de blocos** vs **linhas no body**. Escolhido: linhas no body —
  um só TextField, autosave trivial, mistura texto+tarefas como o Notes. Bloco JSON
  daria rich text mas explode o escopo (não-objetivo).
- **App em página própria** vs **modal**. Escolhido: modal — mantém a metáfora de
  "abrir app" sobre a home, sem rota/navegação nova.

## TDD
- Backend (modelo + endpoints) com testes; frontend (SVG/calc/notes JS) por
  render/smoke. Baseline conhecido: ~14 falhas pré-existentes (staticfiles manifest +
  test_sublink_without_parent_rejected) não relacionadas.
