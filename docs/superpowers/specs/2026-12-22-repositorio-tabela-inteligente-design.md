# Repositório — Tabela inteligente (pesquisa, ordenação, filtro, filtros salvos)

**Data:** 2026-12-22
**Contexto:** a lista de arquivos do repositório (`repositorio/templates/repositorio/browse.html`) já tem paginação server-side (commit 82b2f9f). Agora ficar "mais inteligente": pesquisa + ordenação por coluna + filtro + filtros salvos por usuário.

## Intenção e porquê
O acervo cresce (36 mapas, 18 planilhas, 12 PDFs…) e navegar só por pastas fica lento. O usuário quer achar/filtrar rápido e **salvar os filtros que usa sempre**.

## Decisões do usuário
- **Filtros salvos:** na conta (banco), presets nomeados, cross-device.
- **Pesquisa:** global — atravessa todas as pastas.
- **Escopo:** só a tabela do Repositório agora (não é componente reutilizável ainda).

## Abordagem (server-side, mesma querystring da paginação)
Tudo vira parâmetro GET sobre o queryset, antes de paginar: `?q=&type=&status=&sort=&per_page=&page=`.

**Dois modos de exibição em `browse.html`:**
- **Navegação (sem busca):** como hoje — grade de subpastas + arquivos da pasta atual.
- **Busca ativa (`q` ou `type` ou `status` preenchidos):** modo global — esconde subpastas, lista arquivos de **todas** as pastas que casam, e a tabela ganha uma coluna "Pasta" mostrando onde cada arquivo vive. Um "✕ limpar" volta à navegação.

**Pesquisa (`q`):** `icontains` em `name` + `original_filename` (metadados ficam de fora por ora — busca em JSON não é portável entre SQLite/Postgres).

**Filtro `type`:** map/3d/data/image/pdf/other. Como `kind()` é derivado da extensão (não é coluna), o filtro vira um `Q` por extensões (`name`/`original_filename` iendswith), invertido para "other".

**Filtro `status`:** ready/uploading/error (coluna direta).

**Ordenação (`sort`):** cabeçalhos clicáveis em **Nome** (`name`), **Tamanho** (`size`), **Data** (`created_at`), alternando asc/desc (seta no header). Default `-created_at`. "Tipo" não é ordenável (derivado). Lista branca de valores de `sort`; inválido cai no default.

## Modelo novo (migration 0003)
```python
class SavedView(models.Model):
    user = FK(AUTH_USER_MODEL, related_name="repo_saved_views", on_delete=CASCADE)
    name = CharField(max_length=120)
    query = CharField(max_length=200, blank=True)     # q
    file_type = CharField(max_length=10, blank=True)  # type
    status = CharField(max_length=12, blank=True)
    sort = CharField(max_length=20, blank=True)
    per_page = PositiveIntegerField(default=10)
    created_at = DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["name"]
        unique_together = ("user", "name")   # mesmo nome substitui? -> não; erro amigável/overwrite
```
Única migration nova, linear (sem risco de leaf múltiplo).

## Endpoints novos (`repositorio/urls.py`)
- `saved_view_create` (POST): nome + params atuais → cria/atualiza o preset do `request.user` (upsert por (user,name)).
- `saved_view_delete` (POST, pk): apaga se for do `request.user`.
- Aplicar um preset = link GET para `repositorio:index` + querystring montada a partir dos campos salvos (busca é global, então vai pra raiz).

## UI (browse.html)
- Barra acima da tabela: campo de pesquisa (input + botão 🔎), selects de **Tipo** e **Status**, botão "✕ limpar" quando há busca ativa.
- Cabeçalhos **Nome/Tamanho/Data** viram links de ordenação com seta ▲/▼.
- "⭐ Meus filtros": dropdown listando os `SavedView` do usuário (cada um link que aplica) + excluir; e, quando há filtro ativo, um "Salvar filtro atual" (input de nome → POST).
- Paginação já existente preserva `q/type/status/sort` nos links (hoje só preserva `per_page`) — ajustar para carregar todos os params.

## Gate de segurança
Todos os endpoints novos sob `@menu_required("repositorio")`; `SavedView` sempre filtrado por `request.user` (um usuário nunca vê/apaga preset de outro).

## Fora de escopo (agora)
Busca em metadados; ordenação por Tipo; aplicar o padrão em outras tabelas da intranet; compartilhar presets entre usuários.

## Testes (TDD)
- `_paginate`/filtros: pesquisa casa por nome; filtro type por extensão (map/pdf/other); filtro status; ordenação asc/desc e default; sort inválido cai no default; busca é global (acha em outra pasta); modo navegação mostra subpastas, modo busca esconde.
- SavedView: criar (upsert), aplicar (link reconstrói params), excluir; isolamento por usuário (403/empty pra outro); `menu_required` em todos.
