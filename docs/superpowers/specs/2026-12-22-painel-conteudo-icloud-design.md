# Painel "Conteúdo do site" estilo iCloud — blocos renomeáveis + ícone editável

**Data:** 2026-12-22
**Tela:** `intranet/templates/intranet/content/index.html` (view `content_index`, [intranet/views.py:831](intranet/views.py)). Painel próprio da intranet — NÃO é Jazzmin.

## Intenção
Deixar o painel mais bonito/elegante (grade estilo iCloud: ícone em quadradinho arredondado colorido + texto embaixo) e permitir ao gestor **renomear cada bloco e trocar o ícone**.

## Decisões do usuário
- **Ícone:** ícones de verdade (Font Awesome), coloridos estilo iCloud. Nem emoji, nem upload de imagem.
- **Abrangência:** global (vale pra todos).
- Fazer junto com a tabela inteligente (A + B).

## Como é hoje
`CONTENT_REGISTRY` (dict fixo) define slug→{model, label, icon(emoji)}. `content_index` monta `items` (label/icon/count) só com os slugs que o usuário pode editar. Dois cards fixos no template: "Menu do topo do site" (→ menu_list, badge "ligar/desligar") e "Acervo público" (→ acervo_list, badge "curadoria").

## Abordagem
Camada de **personalização global** sobre os defaults, sem mexer no `CONTENT_REGISTRY`.

**Módulo novo `intranet/content_cards.py`:**
- `CARD_DEFAULTS`: slug → {icon: "fa-solid fa-…", color: "#RRGGBB"} para cada slug do registry + os 2 fixos. Defaults bonitos já mapeados (ex.: projetos=fa-diagram-project azul, equipe=fa-users, etc.).
- `FIXED_CARDS`: os 2 cards não-model (slug, url_name, badge, default_label).
- `ICON_CHOICES`: lista curada de classes FA pro seletor (~150+, buscável).
- `COLOR_PALETTE`: ~12 cores hex estilo iCloud.
- Helpers puros e testáveis.

**Modelo novo `ContentCardConfig` (migration 0010):**
```python
class ContentCardConfig(models.Model):
    slug  = CharField(max_length=60, unique=True)
    label = CharField(max_length=120, blank=True)  # "" => default
    icon  = CharField(max_length=60, blank=True)   # "fa-solid fa-x"; "" => default
    color = CharField(max_length=7, blank=True)    # "#RRGGBB"; "" => default
    order = IntegerField(default=0)                # reservado p/ reordenar (fase 2)
    class Meta: ordering = ["order", "slug"]
```
Global: 1 linha por slug (upsert). Migration única, linear.

**View `content_index` reescrita:** monta lista unificada `cards` (2 fixos + registry que o usuário pode editar), aplicando override do `ContentCardConfig` (label/icon/color caem no default quando vazios). Passa também `can_customize` (= is_manager) e, pro editor, `icon_choices` + `color_palette`. Cada card: `{slug, url, label, icon, color, badge, customizable}`.

**Endpoint novo `content_card_save` (POST, `manager_required`):** slug + label + icon + color → upsert `ContentCardConfig`. Valida: slug ∈ cards conhecidos (senão 404); icon casa `^fa-[a-z0-9 -]+$` (senão ""); color casa `^#[0-9a-fA-F]{6}$` (senão ""). Redireciona pro painel com mensagem. URL em `intranet/urls.py`.

## UI (template)
- Font Awesome 6 Free via CDN no `{% block extra_head %}`.
- Grade iCloud: tiles centralizados, quadradinho ~64–72px arredondado com glyph branco sobre `background` = cor (inline style — cor é dinâmica, driblando o fato de o Tailwind da intranet não escanear classes arbitrárias/injetadas). Label (clamp 2 linhas) e badge embaixo. CSS próprio `.cc-*` no `<style>` (padrão já usado em browse.html).
- `⋮` no canto do tile (só pra `can_customize`), aparece no hover; abre **um** modal-editor reutilizável: input de nome, seletor de ícone (busca + grade de FA), swatches de cor, preview ao vivo. Submit = `<form method=post>` → `content_card_save` (sem depender de fetch). Clicar no tile (fora do ⋮) navega pro conteúdo.

## Segurança
`content_card_save` só gestor (`manager_required`); `⋮` escondido pros demais. Config global não vaza nada sensível. Icon/color sanitizados por regex (renderizados como class/inline-style).

## Fora de escopo (agora)
Arrastar pra reordenar; cores/ícones por usuário; aplicar o estilo em outras tabelas.

## Testes (TDD)
Card usa default quando não há config; config sobrepõe label/icon/color; fixos presentes; `can_customize` True gestor / False colaborador; save cria e depois atualiza (upsert, 1 linha); save é só-gestor (403 colaborador); slug desconhecido 404; icon/color inválidos viram "" (cai no default); index renderiza 200.
