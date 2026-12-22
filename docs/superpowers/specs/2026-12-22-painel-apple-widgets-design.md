# Painel principal da intranet estilo Apple — widgets arrastáveis + catálogo

**Data:** 2026-12-22
**Tela:** `intranet:dashboard` (`dashboard` view, template `intranet/dashboard.html`).

## Intenção
Transformar o painel (mural + contadores + minhas tarefas/prazos/eventos) num dashboard estilo Apple/iCloud: widgets em cards arredondados, **arrastar pra reordenar**, **adicionar/remover** widgets de um catálogo que cobre todo o conteúdo do sistema.

## Decisões do usuário
- Persistência **por usuário** (cada um monta o seu).
- **Reordenar + mostrar/ocultar** (catálogo de adicionar).
- Visual **Apple + identidade LAPOMED** (Cinzel, dourado, fundo claro, cantos arredondados, sombra suave).
- Poder **adicionar mais widgets** relativos a todo o conteúdo do sistema.

## Modelo (migration intranet 0011)
```python
class DashboardLayout(models.Model):
    user  = OneToOneField(AUTH_USER_MODEL, related_name="dashboard_layout", on_delete=CASCADE)
    order = JSONField(default=list)   # lista ordenada de chaves de widget HABILITADOS
```
`order` = widgets ligados, na ordem. Qualquer chave conhecida que não esteja em `order` fica disponível no catálogo. Sem linha → `DEFAULT_ORDER`.

## Registro de widgets (`intranet/dashboard_widgets.py`)
- `CORE_WIDGETS`: dict chave→{title, icon(FA), size} — bespoke:
  `boas-vindas, avisos-tarefas, mural, panorama, eventos, repositorio, equipe, atalhos`.
- **Widgets de conteúdo** gerados do `CONTENT_REGISTRY`: chave `content:<slug>` pros slugs que o usuário pode editar (reusa `can_edit_content`). Um partial único mostra ícone (reaproveita a resolução de `ContentCardConfig`/defaults do painel iCloud — ver [[intranet_painel_icloud]]) + label + contagem + link pro `content_list`.
- `DEFAULT_ORDER = ["boas-vindas","mural","panorama","avisos-tarefas","eventos","repositorio"]`.
- `size` → span no grid: sm/md = 1 coluna, lg = 2 colunas.
- Helper `sanitize_order(order, known)`: só chaves conhecidas, sem duplicatas, preservando ordem.

## View `dashboard` (reescrita)
Computa os dados (como hoje) + contagens de conteúdo. Monta:
- `known` = CORE_WIDGETS + content:<slug> visíveis.
- `order` = `sanitize_order(layout.order or DEFAULT_ORDER, known)`.
- `enabled` = descritores ordenados (key, title, icon, size, partial, dados); `available` = catálogo (known − enabled) pro tray "adicionar".
Passa `enabled`, `available`, e os dados dos widgets.

## Endpoint `dashboard_layout_save` (POST JSON, `intranet_required`)
Body `{order:[...]}` → `sanitize_order` contra as chaves conhecidas do usuário → upsert `DashboardLayout`. Retorna `{ok:true}`. Chamado por JS após arrastar e após adicionar/remover. URL `painel/layout/`.

## Template + partials
- `dashboard.html`: fundo claro; grade `cc`-like (CSS próprio `.dw-*`); container Sortable com cada widget num card (header com título + no modo-edição um `✕` remover + alça de arrasto). Botão **"Editar painel"** alterna o modo (jiggle): mostra remover e abre o tray **"Adicionar widget"** com os `available` (ícone + título + "＋"). Font Awesome via CDN (já carregado no painel iCloud) + SortableJS via CDN.
- Partials `intranet/dashboard/w_<key>.html` (um por widget core) + `w_content.html` (genérico). Reaproveitam a marcação atual (mural, tarefas, prazos, eventos, contadores).
- JS: SortableJS no grid; ao soltar ou adicionar/remover, recolhe a ordem das chaves visíveis e faz POST pro layout_save (fetch + CSRF). Sem framework.

## Segurança
`intranet_required` em tudo; layout é sempre do `request.user` (upsert por user, isolado). Chaves sanitizadas contra a whitelist do próprio usuário (um colaborador não injeta widget de conteúdo que não pode ver).

## Fora de escopo (agora)
Tamanho do widget editável pelo usuário; múltiplas larguras além de sm/md/lg; widgets de terceiros; drag no mobile fino (Sortable cobre touch, mas não vou caprichar em gestos).

## Testes (TDD)
`sanitize_order` (filtra desconhecidas, dedupe, ordem); default quando sem layout; layout aplica ordem; widget oculto (fora do order) vai pro `available`; save faz upsert e sanitiza; isolamento por usuário; colaborador não recebe content widget que não pode ver; `intranet_required`; dashboard renderiza 200.
