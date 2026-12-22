from django.urls import path
from . import views

app_name = "intranet"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("painel/layout/", views.dashboard_layout_save, name="dashboard_layout_save"),
    path("painel/widget/", views.dashboard_widget_save, name="dashboard_widget_save"),
    path("painel/nota/", views.quicknote_save, name="quicknote_save"),
    path("painel/link/", views.userlink_add, name="userlink_add"),
    path("painel/link/<int:pk>/excluir/", views.userlink_delete, name="userlink_delete"),
    path("painel/atalho/", views.shortcut_add, name="shortcut_add"),
    path("painel/atalho/ordem/", views.shortcut_reorder, name="shortcut_reorder"),
    path("painel/atalho/<int:pk>/salvar/", views.shortcut_save, name="shortcut_save"),
    path("painel/atalho/<int:pk>/excluir/", views.shortcut_delete, name="shortcut_delete"),
    # App Notes
    path("painel/notes/dados/", views.notes_data, name="notes_data"),
    path("painel/notes/criar/", views.note_create, name="note_create"),
    path("painel/notes/<int:pk>/salvar/", views.note_save, name="note_save"),
    path("painel/notes/<int:pk>/flag/", views.note_flag, name="note_flag"),
    path("painel/notes/<int:pk>/lixeira/", views.note_trash, name="note_trash"),
    path("painel/notes/<int:pk>/restaurar/", views.note_restore, name="note_restore"),
    path("painel/notes/<int:pk>/excluir/", views.note_delete, name="note_delete"),

    # Mural coletivo do painel
    path("mural/novo/", views.mural_post, name="mural_post"),
    path("mural/<int:pk>/excluir/", views.mural_delete, name="mural_delete"),

    # Eventos
    path("eventos/", views.events_list, name="events_list"),
    path("eventos/novo/", views.event_form, name="event_create"),
    path("eventos/<int:pk>/editar/", views.event_form, name="event_edit"),
    path("eventos/<int:pk>/excluir/", views.event_delete, name="event_delete"),
    path("eventos/<int:pk>/inscritos.csv", views.event_registrations_csv, name="event_registrations_csv"),

    # Tarefas
    path("tarefas/", views.tasks_board, name="tasks_board"),
    path("tarefas/nova/", views.task_form, name="task_create"),
    path("tarefas/<int:pk>/editar/", views.task_form, name="task_edit"),
    path("tarefas/<int:pk>/excluir/", views.task_delete, name="task_delete"),
    path("tarefas/mover/", views.task_move, name="task_move"),

    # Quadros (gerenciador estilo Monday)
    path("quadros/", views.boards_list, name="boards_list"),
    path("quadros/novo/", views.board_create, name="board_create"),
    path("quadros/<slug:slug>/", views.board_detail, name="board_detail"),
    path("quadros/<slug:slug>/editar/", views.board_edit, name="board_edit"),

    # Itens dos quadros
    path("itens/novo/", views.item_create, name="item_create"),
    path("itens/<int:pk>/editar/", views.item_edit, name="item_edit"),
    path("itens/<int:pk>/excluir/", views.item_delete, name="item_delete"),
    path("itens/<int:pk>/celula/", views.item_cell_update, name="item_cell_update"),
    path("itens/mover/", views.item_move, name="item_move"),
    path("itens/<int:pk>/updates/", views.item_updates, name="item_updates"),
    path("quadros/<slug:slug>/kanban/", views.board_kanban, name="board_kanban"),
    path("quadros/<slug:slug>/timeline/", views.board_timeline, name="board_timeline"),
    path("quadros/<slug:slug>/calendario/", views.board_calendar, name="board_calendar"),
    path("quadros/<slug:slug>/calendario/feed/", views.board_calendar_feed, name="board_calendar_feed"),

    # Colunas dinâmicas (Fase 2)
    path("quadros/<slug:slug>/colunas/nova/", views.column_create, name="column_create"),
    path("colunas/<int:pk>/editar/", views.column_edit, name="column_edit"),
    path("colunas/<int:pk>/excluir/", views.column_delete, name="column_delete"),

    # Calendário
    path("calendario/", views.calendar, name="calendar"),
    path("calendario/feed/", views.calendar_feed, name="calendar_feed"),

    # Equipe / contas
    path("equipe/", views.team_list, name="team_list"),
    path("equipe/conta/nova/", views.user_form, name="user_create"),
    path("equipe/conta/<int:pk>/editar/", views.user_form, name="user_edit"),

    # Menu do topo do site (NavItem) — prefixo próprio p/ não colidir com conteudo/<slug>
    path("menu/", views.menu_list, name="menu_list"),
    path("menu/novo/", views.menu_form, name="menu_create"),
    path("menu/<int:pk>/editar/", views.menu_form, name="menu_edit"),
    path("menu/<int:pk>/toggle/", views.menu_toggle, name="menu_toggle"),
    path("menu/<int:pk>/excluir/", views.menu_delete, name="menu_delete"),
    path("menu/reordenar/", views.menu_reorder, name="menu_reorder"),

    # Conteúdo do site (genérico)
    path("conteudo/", views.content_index, name="content_index"),
    path("conteudo/bloco/salvar/", views.content_card_save, name="content_card_save"),
    path("conteudo/<slug:slug>/", views.content_list, name="content_list"),
    path("conteudo/<slug:slug>/novo/", views.content_form, name="content_create"),
    path("conteudo/<slug:slug>/<int:pk>/editar/", views.content_form, name="content_edit"),
    path("conteudo/<slug:slug>/<int:pk>/excluir/", views.content_delete, name="content_delete"),
]
