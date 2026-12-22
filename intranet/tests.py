import json

from django.apps import apps
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Event, EventRegistration, NavItem
from .models import (
    Task, IntranetAccess,
    Board, StatusLabel, Group, Item, Update, seed_default_board,
    BoardColumn, ItemValue, seed_board_columns, MuralPost,
)


class IntranetAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("gestor", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)

        # colaborador: só Eventos (menu) + Publicações (conteúdo)
        cls.colab = User.objects.create_user("colab", password="x")
        IntranetAccess.objects.create(
            user=cls.colab,
            menu_eventos=True, menu_tarefas=False, menu_calendario=False, menu_equipe=False,
            content_publicacoes=True,
        )

        # sem acesso nenhum (sem IntranetAccess)
        cls.outsider = User.objects.create_user("fora", password="x")

    # --- gating básico ---
    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse("intranet:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/intranet/login/", r.url)

    def test_outsider_blocked(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse("intranet:dashboard")).status_code, 403)

    def test_manager_sees_all_pages(self):
        self.client.force_login(self.manager)
        for name in ["dashboard", "events_list", "tasks_board", "calendar",
                     "calendar_feed", "team_list", "content_index",
                     "event_create", "task_create", "user_create"]:
            with self.subTest(view=name):
                self.assertEqual(self.client.get(reverse(f"intranet:{name}")).status_code, 200)

    # --- permissão por menu ---
    def test_collaborator_menu_gating(self):
        self.client.force_login(self.colab)
        self.assertEqual(self.client.get(reverse("intranet:dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("intranet:events_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("intranet:tasks_board")).status_code, 403)
        self.assertEqual(self.client.get(reverse("intranet:calendar")).status_code, 403)
        self.assertEqual(self.client.get(reverse("intranet:team_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("intranet:user_create")).status_code, 403)

    def test_sidebar_shows_only_allowed_menus(self):
        self.client.force_login(self.colab)
        html = self.client.get(reverse("intranet:dashboard")).content.decode()
        self.assertIn(reverse("intranet:events_list"), html)       # tem Eventos
        self.assertNotIn(reverse("intranet:tasks_board"), html)    # não tem Tarefas
        self.assertNotIn(reverse("intranet:calendar"), html)       # não tem Calendário

    # --- permissão por tipo de conteúdo ---
    def test_content_per_type(self):
        self.client.force_login(self.colab)
        # tem Publicações
        self.assertEqual(self.client.get(reverse("intranet:content_index")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("intranet:content_list", args=["publicacoes"])).status_code, 200)
        # NÃO tem Projetos
        self.assertEqual(
            self.client.get(reverse("intranet:content_list", args=["projetos"])).status_code, 403)

    # --- eventos / vitrine pública ---
    def test_event_create_and_public_surface(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:event_create"), {
            "title": "Palestra Teste", "description": "<p>oi</p>",
            "start_at": "2030-01-01T10:00", "category": "palestra", "published": "on",
        })
        self.assertEqual(r.status_code, 302)
        ev = Event.objects.get(title="Palestra Teste")
        self.assertTrue(ev.published and ev.slug)
        pub = self.client.get(reverse("events_list"))
        self.assertContains(pub, "Palestra Teste")
        self.assertEqual(self.client.get(ev.get_absolute_url()).status_code, 200)

    def test_event_with_program(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:event_create"), {
            "title": "Simpósio X", "subtitle": "Pesquisas em andamento",
            "start_at": "2030-02-01T09:00", "category": "congresso", "published": "on",
            "event_format": "Online (Teams)",
            "prog_time": ["9:45", "10:00"],
            "prog_speakers": ["Fulano (USP)", ""],
            "prog_title": ["Abertura", "BREAK"],
        })
        self.assertEqual(r.status_code, 302)
        ev = Event.objects.get(title="Simpósio X")
        self.assertEqual(ev.program_items.count(), 2)
        self.assertEqual(ev.subtitle, "Pesquisas em andamento")
        pub = self.client.get(ev.get_absolute_url())
        self.assertContains(pub, "Programa")
        self.assertContains(pub, "Fulano (USP)")
        self.assertContains(pub, "Online (Teams)")

    def test_unpublished_event_hidden(self):
        Event.objects.create(title="Rascunho", start_at=timezone.now(), published=False)
        self.assertNotContains(self.client.get(reverse("events_list")), "Rascunho")

    # --- tarefas ---
    def test_task_create_and_move(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("intranet:task_create"),
                         {"title": "Fazer X", "priority": "media", "status": "todo"})
        t = Task.objects.get(title="Fazer X")
        r = self.client.post(reverse("intranet:task_move"),
                             data=json.dumps({"task_id": t.pk, "status": "doing", "ordered_ids": [t.pk]}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        t.refresh_from_db()
        self.assertEqual(t.status, "doing")

    # --- atalho de criação pelo calendário (?date=) ---
    def test_event_create_prefills_date_from_calendar(self):
        self.client.force_login(self.manager)
        html = self.client.get(
            reverse("intranet:event_create") + "?date=2030-05-01").content.decode()
        self.assertIn("2030-05-01T09:00", html)

    def test_task_create_prefills_date_from_calendar(self):
        self.client.force_login(self.manager)
        html = self.client.get(
            reverse("intranet:task_create") + "?date=2030-05-01").content.decode()
        self.assertIn('value="2030-05-01"', html)

    # --- gestão de contas cria o acesso ---
    def test_manager_creates_account_with_perms(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:user_create"), {
            "username": "novo", "first_name": "No", "last_name": "Vo",
            "email": "n@x.com", "is_active": "on", "password": "senha123",
            "menu_eventos": "on", "content_publicacoes": "on",
        })
        self.assertEqual(r.status_code, 302)
        u = User.objects.get(username="novo")
        acc = u.intranet_access
        self.assertTrue(acc.menu_eventos)
        self.assertTrue(acc.content_publicacoes)
        self.assertFalse(acc.menu_tarefas)
        self.assertFalse(acc.is_manager)


class EventRegistrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("gestor2", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)
        cls.event = Event.objects.create(
            title="Simpósio Inscrição", start_at=timezone.now(),
            published=True, registration_open=True)

    def _data(self, **over):
        d = {"name": "Maria Silva", "email": "maria@ex.com",
             "institution": "USP", "consent": "on"}
        d.update(over)
        return d

    def test_register_success(self):
        url = reverse("event_register", args=[self.event.slug])
        r = self.client.post(url, self._data())
        self.assertContains(r, "confirmada")
        self.assertEqual(self.event.registrations.count(), 1)

    def test_consent_required(self):
        url = reverse("event_register", args=[self.event.slug])
        data = self._data()
        data.pop("consent")
        self.client.post(url, data)
        self.assertEqual(self.event.registrations.count(), 0)

    def test_duplicate_email_blocked(self):
        url = reverse("event_register", args=[self.event.slug])
        self.client.post(url, self._data())
        r = self.client.post(url, self._data(name="Outro Nome"))
        self.assertContains(r, "já está inscrito")
        self.assertEqual(self.event.registrations.count(), 1)

    def test_closed_registration_404(self):
        self.event.registration_open = False
        self.event.save()
        r = self.client.get(reverse("event_register", args=[self.event.slug]))
        self.assertEqual(r.status_code, 404)

    def test_invalid_cpf(self):
        url = reverse("event_register", args=[self.event.slug])
        self.client.post(url, self._data(document_type="cpf", document_number="111.111.111-11"))
        self.assertEqual(self.event.registrations.count(), 0)

    def test_valid_cpf_ok(self):
        url = reverse("event_register", args=[self.event.slug])
        # CPF válido de teste
        self.client.post(url, self._data(document_type="cpf", document_number="529.982.247-25"))
        self.assertEqual(self.event.registrations.count(), 1)

    def test_honeypot_drops_silently(self):
        url = reverse("event_register", args=[self.event.slug])
        r = self.client.post(url, self._data(website="http://spam"))
        self.assertContains(r, "confirmada")
        self.assertEqual(self.event.registrations.count(), 0)

    def test_csv_export_requires_login_and_lists(self):
        EventRegistration.objects.create(event=self.event, name="Ana", email="a@x.com", institution="UFRJ")
        csv_url = reverse("intranet:event_registrations_csv", args=[self.event.pk])
        self.assertEqual(self.client.get(csv_url).status_code, 302)  # anônimo -> login
        self.client.force_login(self.manager)
        r = self.client.get(csv_url)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Ana", r.content.decode("utf-8"))


class MenuManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("gestor3", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)
        cls.outsider = User.objects.create_user("fora3", password="x")

    def setUp(self):
        self.client.force_login(self.manager)

    def test_list_page_ok(self):
        NavItem.objects.create(label="Home", kind="home", order=0)
        r = self.client.get(reverse("intranet:menu_list"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Home")

    def test_outsider_blocked(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse("intranet:menu_list")).status_code, 403)

    def test_create_custom_link_assigns_order(self):
        NavItem.objects.create(label="Home", kind="home", order=3)
        r = self.client.post(reverse("intranet:menu_create"), {
            "label": "Contato", "kind": "custom", "custom_url": "/contato/", "active": "on",
        })
        self.assertEqual(r.status_code, 302)
        item = NavItem.objects.get(label="Contato")
        self.assertTrue(item.active)
        self.assertEqual(item.order, 4)  # após o maior order existente

    def test_sublink_without_parent_rejected(self):
        r = self.client.post(reverse("intranet:menu_create"), {
            "label": "Instagram", "kind": "sublink", "custom_url": "https://insta",
        })
        self.assertEqual(r.status_code, 200)  # re-renderiza com erro
        self.assertFalse(NavItem.objects.filter(label="Instagram").exists())

    def test_sublink_with_social_parent_ok(self):
        parent = NavItem.objects.create(label="Redes", kind="social", order=0)
        r = self.client.post(reverse("intranet:menu_create"), {
            "label": "Instagram", "kind": "sublink", "custom_url": "https://insta",
            "parent": parent.pk,
        })
        self.assertEqual(r.status_code, 302)
        child = NavItem.objects.get(label="Instagram")
        self.assertEqual(child.parent_id, parent.pk)

    def test_toggle_flips_active(self):
        item = NavItem.objects.create(label="Eventos", kind="events", active=True, order=0)
        r = self.client.post(reverse("intranet:menu_toggle", args=[item.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["active"])
        item.refresh_from_db()
        self.assertFalse(item.active)

    def test_reorder_persists(self):
        a = NavItem.objects.create(label="A", kind="custom", custom_url="/a/", order=0)
        b = NavItem.objects.create(label="B", kind="custom", custom_url="/b/", order=1)
        r = self.client.post(reverse("intranet:menu_reorder"),
                             data=json.dumps({"ordered_ids": [b.pk, a.pk]}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual(b.order, 0)
        self.assertEqual(a.order, 1)

    def test_delete_removes(self):
        item = NavItem.objects.create(label="X", kind="custom", custom_url="/x/", order=0)
        r = self.client.post(reverse("intranet:menu_delete", args=[item.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(NavItem.objects.filter(pk=item.pk).exists())


class MuralTests(TestCase):
    """Mural coletivo do painel: todos postam/veem; autor ou gestor apagam."""
    @classmethod
    def setUpTestData(cls):
        cls.a = User.objects.create_user("mural_a", password="x")
        IntranetAccess.objects.create(user=cls.a, is_manager=False)
        cls.b = User.objects.create_user("mural_b", password="x")
        IntranetAccess.objects.create(user=cls.b, is_manager=False)
        cls.manager = User.objects.create_user("mural_m", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)
        cls.outsider = User.objects.create_user("mural_out", password="x")

    def test_post_is_shared_and_shows_for_everyone(self):
        self.client.force_login(self.a)
        r = self.client.post(reverse("intranet:mural_post"), {"body": "Nao esquecam a reuniao"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(MuralPost.objects.count(), 1)
        self.client.force_login(self.b)  # outro usuário vê o mesmo recado
        html = self.client.get(reverse("intranet:dashboard")).content.decode()
        self.assertIn("Nao esquecam a reuniao", html)

    def test_empty_body_creates_nothing(self):
        self.client.force_login(self.a)
        self.client.post(reverse("intranet:mural_post"), {"body": "   "})
        self.assertEqual(MuralPost.objects.count(), 0)

    def test_author_deletes_own(self):
        self.client.force_login(self.a)
        p = MuralPost.objects.create(author=self.a, body="meu recado")
        r = self.client.post(reverse("intranet:mural_delete", args=[p.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(MuralPost.objects.filter(pk=p.pk).exists())

    def test_non_author_cannot_delete(self):
        p = MuralPost.objects.create(author=self.a, body="recado do A")
        self.client.force_login(self.b)
        r = self.client.post(reverse("intranet:mural_delete", args=[p.pk]))
        self.assertEqual(r.status_code, 403)
        self.assertTrue(MuralPost.objects.filter(pk=p.pk).exists())

    def test_manager_deletes_any(self):
        p = MuralPost.objects.create(author=self.a, body="recado do A")
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:mural_delete", args=[p.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(MuralPost.objects.filter(pk=p.pk).exists())

    def test_outsider_blocked(self):
        self.client.force_login(self.outsider)
        r = self.client.post(reverse("intranet:mural_post"), {"body": "x"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(MuralPost.objects.count(), 0)


class DashboardPersonalTests(TestCase):
    """Cards clicáveis e 'Próximos prazos' filtrado pelo usuário."""
    @classmethod
    def setUpTestData(cls):
        cls.u = User.objects.create_user("dp_u", password="x")
        IntranetAccess.objects.create(user=cls.u, is_manager=True)
        cls.other = User.objects.create_user("dp_o", password="x")
        IntranetAccess.objects.create(user=cls.other, is_manager=True)
        cls.board = Board.objects.create(name="Q")
        StatusLabel.objects.create(board=cls.board, key="todo", title="A fazer", color="#6b7280", order=0)
        cls.group = Group.objects.create(board=cls.board, name="Geral")

    def test_upcoming_deadlines_are_per_user(self):
        from datetime import date, timedelta
        soon = date.today() + timedelta(days=3)
        mine = Item.objects.create(board=self.board, group=self.group, name="Minha tarefa",
                                   status_key="todo", due_date=soon)
        mine.assignees.add(self.u)
        theirs = Item.objects.create(board=self.board, group=self.group, name="Tarefa do outro",
                                     status_key="todo", due_date=soon)
        theirs.assignees.add(self.other)
        self.client.force_login(self.u)
        names = [t.name for t in self.client.get(reverse("intranet:dashboard")).context["upcoming_deadlines"]]
        self.assertIn("Minha tarefa", names)
        self.assertNotIn("Tarefa do outro", names)

    def test_dashboard_cards_link_to_pages(self):
        self.client.force_login(self.u)
        html = self.client.get(reverse("intranet:dashboard")).content.decode()
        self.assertIn(reverse("intranet:boards_list"), html)
        self.assertIn(reverse("intranet:events_list"), html)


class BoardModelTests(TestCase):
    def test_board_slug_is_generated_and_unique(self):
        b1 = Board.objects.create(name="Projeto Maresias")
        b2 = Board.objects.create(name="Projeto Maresias")
        self.assertEqual(b1.slug, "projeto-maresias")
        self.assertNotEqual(b2.slug, b1.slug)

    def test_statuslabel_unique_per_board(self):
        b = Board.objects.create(name="Q")
        StatusLabel.objects.create(board=b, key="todo", title="A fazer", color="#6b7280")
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                StatusLabel.objects.create(board=b, key="todo", title="Dup", color="#000000")

    def test_group_and_item_ordering(self):
        b = Board.objects.create(name="Q")
        g = Group.objects.create(board=b, name="Geral", order=0)
        i2 = Item.objects.create(board=b, group=g, name="Segundo", order=2)
        i1 = Item.objects.create(board=b, group=g, name="Primeiro", order=1)
        self.assertEqual(list(b.items.all()), [i1, i2])

    def test_seed_default_board_copies_tasks(self):
        # a data migration 0006 cria o board vazio no banco de teste; partimos limpos
        Board.objects.filter(slug="tarefas-gerais").delete()
        u = User.objects.create_user("t1", password="x")
        t = Task.objects.create(title="Fazer X", priority="alta", status="doing", created_by=u)
        t.assignees.add(u)
        seed_default_board(apps)
        board = Board.objects.get(slug="tarefas-gerais")
        self.assertEqual(board.status_labels.count(), 3)
        item = board.items.get(name="Fazer X")
        self.assertEqual(item.status_key, "doing")
        self.assertEqual(item.priority, "alta")
        self.assertIn(u, item.assignees.all())

    def test_seed_is_idempotent(self):
        Board.objects.filter(slug="tarefas-gerais").delete()
        seed_default_board(apps)
        seed_default_board(apps)
        self.assertEqual(Board.objects.filter(slug="tarefas-gerais").count(), 1)


class BoardViewTests(TestCase):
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
        b = Board.objects.create(name="Q")
        g = Group.objects.create(board=b, name="Geral")
        Item.objects.create(board=b, group=g, name="Tarefa A")
        html = self.client.get(reverse("intranet:board_detail", args=[b.slug])).content.decode()
        self.assertIn("Tarefa A", html)


class ItemViewTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.colab = User.objects.create_user("c", password="x")
        IntranetAccess.objects.create(user=self.colab, menu_tarefas=False)
        self.b = Board.objects.create(name="Q")
        for i, spec in enumerate([
            {"key": "todo", "title": "A fazer", "color": "#6b7280"},
            {"key": "doing", "title": "Fazendo", "color": "#f0c300"},
        ]):
            StatusLabel.objects.create(board=self.b, order=i, **spec)
        self.g = Group.objects.create(board=self.b, name="Geral")
        self.item = Item.objects.create(board=self.b, group=self.g, name="Item 1", status_key="todo")

    def test_create_item_in_group(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("intranet:item_create"),
                         {"board": self.b.pk, "group": self.g.pk, "name": "Nova"})
        self.assertTrue(Item.objects.filter(group=self.g, name="Nova").exists())

    def test_cell_update_changes_single_field(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": "priority", "value": "alta"})
        self.assertEqual(r.status_code, 200)
        self.item.refresh_from_db()
        self.assertEqual(self.item.priority, "alta")

    def test_cell_update_rejects_unknown_field(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": "is_superuser", "value": "1"})
        self.assertEqual(r.status_code, 400)

    def test_item_endpoints_require_tarefas_menu(self):
        self.client.force_login(self.colab)
        r = self.client.post(reverse("intranet:item_create"),
                             {"board": self.b.pk, "group": self.g.pk, "name": "X"})
        self.assertEqual(r.status_code, 403)

    def test_cell_update_rejects_unknown_status(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": "status_key", "value": "inexistente"})
        self.assertEqual(r.status_code, 400)


class KanbanMoveTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.b = Board.objects.create(name="Q")
        for i, spec in enumerate([
            {"key": "todo", "title": "A fazer", "color": "#6b7280"},
            {"key": "doing", "title": "Fazendo", "color": "#f0c300"},
        ]):
            StatusLabel.objects.create(board=self.b, order=i, **spec)
        self.g = Group.objects.create(board=self.b, name="Geral")
        self.i1 = Item.objects.create(board=self.b, group=self.g, name="I1", status_key="todo")
        self.client.force_login(self.manager)

    def test_kanban_groups_by_status(self):
        html = self.client.get(reverse("intranet:board_kanban", args=[self.b.slug])).content.decode()
        self.assertIn("A fazer", html)
        self.assertIn("Fazendo", html)
        self.assertIn("I1", html)

    def test_move_changes_status_and_order(self):
        r = self.client.post(reverse("intranet:item_move"),
            data=json.dumps({"item_id": self.i1.pk, "status_key": "doing", "ordered_ids": [self.i1.pk]}),
            content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.i1.refresh_from_db()
        self.assertEqual(self.i1.status_key, "doing")

    def test_move_rejects_foreign_status(self):
        r = self.client.post(reverse("intranet:item_move"),
            data=json.dumps({"item_id": self.i1.pk, "status_key": "zzz", "ordered_ids": [self.i1.pk]}),
            content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_move_rejects_bad_payload(self):
        r = self.client.post(reverse("intranet:item_move"),
            data="{not json", content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_move_to_sem_status_persists(self):
        # i1 começa em 'todo'; soltar na coluna "Sem status" manda status_key=""
        r = self.client.post(reverse("intranet:item_move"),
            data=json.dumps({"item_id": self.i1.pk, "status_key": "", "ordered_ids": [self.i1.pk]}),
            content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.i1.refresh_from_db()
        self.assertEqual(self.i1.status_key, "")

    def test_kanban_always_renders_sem_status_column(self):
        # setUp não tem órfãos (i1 é 'todo'); a coluna-alvo precisa existir mesmo assim
        html = self.client.get(reverse("intranet:board_kanban", args=[self.b.slug])).content.decode()
        self.assertIn("Sem status", html)
        self.assertIn('data-status=""', html)


class ItemUpdatesTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.b = Board.objects.create(name="Q")
        self.g = Group.objects.create(board=self.b, name="Geral")
        self.item = Item.objects.create(board=self.b, group=self.g, name="Item 1")
        self.client.force_login(self.manager)

    def test_post_update_creates_and_lists(self):
        r = self.client.post(reverse("intranet:item_updates", args=[self.item.pk]),
                             {"body": "Primeiro comentário"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.item.updates.count(), 1)
        self.assertEqual(self.item.updates.first().author, self.manager)
        self.assertContains(r, "Primeiro comentário")

    def test_get_lists_in_order(self):
        Update.objects.create(item=self.item, author=self.manager, body="Um")
        Update.objects.create(item=self.item, author=self.manager, body="Dois")
        html = self.client.get(reverse("intranet:item_updates", args=[self.item.pk])).content.decode()
        self.assertLess(html.index("Um"), html.index("Dois"))

    def test_empty_body_creates_nothing(self):
        r = self.client.post(reverse("intranet:item_updates", args=[self.item.pk]), {"body": "   "})
        self.assertEqual(self.item.updates.count(), 0)
        self.assertEqual(r.status_code, 200)


class ReviewFixTests(TestCase):
    """Reproduz os achados Important da revisão final."""
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.client.force_login(self.manager)
        self.b = Board.objects.create(name="Q")
        StatusLabel.objects.create(board=self.b, key="todo", title="A fazer", color="#6b7280", order=0)
        StatusLabel.objects.create(board=self.b, key="done", title="Concluído", color="#3f7d5c", is_done=True, order=1)
        self.g = Group.objects.create(board=self.b, name="Geral")
        self.item = Item.objects.create(board=self.b, group=self.g, name="Item 1", status_key="todo")

    # Important #1 — dashboard/calendário refletem Itens
    def test_dashboard_counts_items(self):
        Item.objects.create(board=self.b, group=self.g, name="Pronto", status_key="done")
        counts = self.client.get(reverse("intranet:dashboard")).context["counts"]
        self.assertEqual(counts["abertos"], 1)   # Item 1 (todo)
        self.assertEqual(counts["concluidos"], 1) # Pronto (done)

    def test_calendar_feed_includes_open_item(self):
        from datetime import date
        self.item.due_date = date(2030, 5, 1)
        self.item.save()
        data = json.loads(self.client.get(reverse("intranet:calendar_feed")).content)
        self.assertTrue(any("Item 1" in d["title"] for d in data))

    # Important #3 (promovido de Minor) — item_cell_update valida name/due_date
    def test_cell_update_rejects_overlong_name(self):
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": "name", "value": "x" * 201})
        self.assertEqual(r.status_code, 400)

    def test_cell_update_rejects_empty_name(self):
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": "name", "value": "   "})
        self.assertEqual(r.status_code, 400)

    def test_cell_update_rejects_invalid_due_date(self):
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": "due_date", "value": "2030-13-40"})
        self.assertEqual(r.status_code, 400)

    # Important #2 — migration 0006 auto-contida (não importa código vivo)
    def test_migration_0006_is_self_contained(self):
        import pathlib
        src = pathlib.Path("intranet/migrations/0006_seed_default_board.py").read_text(encoding="utf-8")
        self.assertNotIn("from intranet.models import", src)
        self.assertNotIn("import intranet.models", src)


class MinorFixTests(TestCase):
    """Minors da revisão final que viraram requisito (Kanban perfeito + qualidade)."""
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.client.force_login(self.manager)
        self.b = Board.objects.create(name="Q")
        StatusLabel.objects.create(board=self.b, key="todo", title="A fazer", color="#6b7280", order=0)
        self.g = Group.objects.create(board=self.b, name="Geral")

    # Minor — ItemForm valida status_key contra os rótulos do quadro
    def test_item_form_rejects_foreign_status_key(self):
        from intranet.forms import ItemForm
        form = ItemForm(
            data={"name": "X", "group": self.g.pk, "status_key": "zzz", "priority": "media"},
            board=self.b)
        self.assertFalse(form.is_valid())
        self.assertIn("status_key", form.errors)

    def test_item_form_accepts_known_and_empty_status_key(self):
        from intranet.forms import ItemForm
        known = ItemForm(
            data={"name": "X", "group": self.g.pk, "status_key": "todo", "priority": "media"},
            board=self.b)
        self.assertTrue(known.is_valid(), known.errors)
        empty = ItemForm(
            data={"name": "Y", "group": self.g.pk, "status_key": "", "priority": "media"},
            board=self.b)
        self.assertTrue(empty.is_valid(), empty.errors)

    # Minor — boards_list sem N+1 (contagem de itens não escala com nº de quadros)
    def test_boards_list_query_count_is_constant(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        Board.objects.create(name="A")
        with CaptureQueriesContext(connection) as c1:
            self.client.get(reverse("intranet:boards_list"))
        Board.objects.create(name="B")
        Board.objects.create(name="C")
        with CaptureQueriesContext(connection) as c2:
            self.client.get(reverse("intranet:boards_list"))
        self.assertEqual(len(c1.captured_queries), len(c2.captured_queries))


# ---------------------------------------------------------------------------
# Fase 2 — Colunas dinâmicas (EAV)
# ---------------------------------------------------------------------------
class ColumnTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.client.force_login(self.manager)

    def test_board_create_seeds_system_columns(self):
        r = self.client.post(reverse("intranet:board_create"), {"name": "Esc 2027"})
        self.assertEqual(r.status_code, 302)
        b = Board.objects.get(name="Esc 2027")
        keys = set(b.columns.filter(is_system=True).values_list("key", flat=True))
        self.assertEqual(keys, {"name", "status", "assignees", "due_date", "priority"})
        self.assertEqual(b.columns.count(), 5)

    def test_seed_board_columns_idempotent(self):
        b = Board.objects.create(name="Q")
        seed_board_columns(b)
        seed_board_columns(b)
        self.assertEqual(b.columns.filter(is_system=True).count(), 5)

    def test_migration_seeded_default_board_columns(self):
        # a migração 0007 deve ter criado as colunas de sistema do 'tarefas-gerais'
        b = Board.objects.get(slug="tarefas-gerais")
        self.assertEqual(b.columns.filter(is_system=True).count(), 5)

    def test_add_dynamic_text_column(self):
        b = Board.objects.create(name="Q")
        seed_board_columns(b)
        r = self.client.post(reverse("intranet:column_create", args=[b.slug]),
                             {"label": "Notas", "kind": "text"})
        self.assertEqual(r.status_code, 302)
        col = b.columns.get(label="Notas")
        self.assertFalse(col.is_system)
        self.assertEqual(col.kind, "text")
        self.assertEqual(col.key, "notas")

    def test_add_column_rejects_bad_kind(self):
        b = Board.objects.create(name="Q")
        r = self.client.post(reverse("intranet:column_create", args=[b.slug]),
                             {"label": "X", "kind": "status"})  # status não é criável
        self.assertEqual(r.status_code, 400)

    def test_add_dropdown_column_stores_options(self):
        b = Board.objects.create(name="Q")
        self.client.post(reverse("intranet:column_create", args=[b.slug]),
                         {"label": "Fase", "kind": "dropdown", "options": "Campo\nLaboratório"})
        col = b.columns.get(label="Fase")
        values = {o["value"] for o in col.settings["options"]}
        self.assertEqual(values, {"campo", "laboratorio"})

    def test_cannot_delete_system_column(self):
        b = Board.objects.create(name="Q")
        seed_board_columns(b)
        col = b.columns.get(key="status")
        r = self.client.post(reverse("intranet:column_delete", args=[col.pk]))
        self.assertEqual(r.status_code, 400)
        self.assertTrue(b.columns.filter(pk=col.pk).exists())

    def test_delete_dynamic_column_removes_values(self):
        b = Board.objects.create(name="Q")
        g = Group.objects.create(board=b, name="Geral")
        item = Item.objects.create(board=b, group=g, name="I")
        col = BoardColumn.objects.create(board=b, key="notas", label="Notas", kind="text", order=10)
        ItemValue.objects.create(item=item, column=col, value={"v": "oi"})
        r = self.client.post(reverse("intranet:column_delete", args=[col.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(BoardColumn.objects.filter(pk=col.pk).exists())
        self.assertFalse(ItemValue.objects.filter(column_id=col.pk).exists())

    def test_board_detail_renders_dynamic_column(self):
        b = Board.objects.create(name="Q")
        seed_board_columns(b)
        g = Group.objects.create(board=b, name="Geral")
        item = Item.objects.create(board=b, group=g, name="I")
        col = BoardColumn.objects.create(board=b, key="notas", label="Minhas Notas", kind="text", order=10)
        ItemValue.objects.create(item=item, column=col, value={"v": "lembrete"})
        html = self.client.get(reverse("intranet:board_detail", args=[b.slug])).content.decode()
        self.assertIn("Minhas Notas", html)   # cabeçalho
        self.assertIn("lembrete", html)        # valor


class DynamicCellTests(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user("m", password="x")
        IntranetAccess.objects.create(user=self.manager, is_manager=True)
        self.client.force_login(self.manager)
        self.b = Board.objects.create(name="Q")
        self.g = Group.objects.create(board=self.b, name="Geral")
        self.item = Item.objects.create(board=self.b, group=self.g, name="I")

    def _col(self, kind, **kw):
        return BoardColumn.objects.create(
            board=self.b, key=kw.pop("key", kind), label=kw.pop("label", kind.title()),
            kind=kind, order=10, settings=kw.pop("settings", {}))

    def _post(self, col, value):
        return self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                                {"field": f"col:{col.pk}", "value": value})

    def test_text_roundtrip(self):
        col = self._col("text")
        r = self._post(col, "Olá")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ItemValue.objects.get(item=self.item, column=col).value, {"v": "Olá"})

    def test_number_valid_and_invalid(self):
        col = self._col("number")
        self.assertEqual(self._post(col, "abc").status_code, 400)
        self.assertEqual(self._post(col, "42").status_code, 200)
        self.assertEqual(ItemValue.objects.get(item=self.item, column=col).value, {"v": 42})

    def test_date_invalid_and_valid(self):
        col = self._col("date")
        self.assertEqual(self._post(col, "2030-13-40").status_code, 400)
        self.assertEqual(self._post(col, "2030-05-01").status_code, 200)
        self.assertEqual(ItemValue.objects.get(item=self.item, column=col).value, {"v": "2030-05-01"})

    def test_checkbox(self):
        col = self._col("checkbox")
        self._post(col, "true")
        self.assertEqual(ItemValue.objects.get(item=self.item, column=col).value, {"v": True})

    def test_dropdown_validates_option(self):
        col = self._col("dropdown", settings={"options": [{"value": "a", "label": "A"}]})
        self.assertEqual(self._post(col, "zzz").status_code, 400)
        self.assertEqual(self._post(col, "a").status_code, 200)

    def test_link_roundtrip(self):
        col = self._col("link")
        self._post(col, "https://usp.br")
        self.assertEqual(ItemValue.objects.get(item=self.item, column=col).value, {"v": "https://usp.br"})

    def test_people_roundtrip(self):
        col = self._col("people")
        u = User.objects.create_user("p2", password="x")
        r = self.client.post(reverse("intranet:item_cell_update", args=[self.item.pk]),
                             {"field": f"col:{col.pk}", "value": [self.manager.pk, u.pk]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(ItemValue.objects.get(item=self.item, column=col).value["v"]),
                         {self.manager.pk, u.pk})

    def test_cell_update_rejects_foreign_column(self):
        other = Board.objects.create(name="Outro")
        col = BoardColumn.objects.create(board=other, key="x", label="X", kind="text", order=0)
        self.assertEqual(self._post(col, "y").status_code, 404)

    def test_cannot_write_system_column_via_dynamic_path(self):
        seed_board_columns(self.b)
        sys_status = self.b.columns.get(key="status")
        self.assertEqual(self._post(sys_status, "todo").status_code, 400)

    def test_update_overwrites(self):
        col = self._col("text")
        self._post(col, "um")
        self._post(col, "dois")
        self.assertEqual(ItemValue.objects.filter(item=self.item, column=col).count(), 1)
        self.assertEqual(ItemValue.objects.get(item=self.item, column=col).value, {"v": "dois"})

    def test_board_detail_renders_every_kind_without_error(self):
        # protege o template _cell_dynamic contra erro de render em qualquer tipo
        seed_board_columns(self.b)
        for i, kind in enumerate(["text", "number", "date", "dropdown", "checkbox", "link", "people"]):
            settings = {"options": [{"value": "a", "label": "A"}]} if kind == "dropdown" else {}
            BoardColumn.objects.create(board=self.b, key=f"c{i}", label=f"Col {kind}",
                                       kind=kind, order=10 + i, settings=settings)
        r = self.client.get(reverse("intranet:board_detail", args=[self.b.slug]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Col people")
        self.assertContains(r, "Col dropdown")


class ContentCardTests(TestCase):
    """Painel 'Conteúdo do site' estilo iCloud: personalização global de blocos."""
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("ccgestor", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)
        cls.colab = User.objects.create_user("cccolab", password="x")
        IntranetAccess.objects.create(user=cls.colab, content_publicacoes=True)

    def _cards(self, user):
        self.client.force_login(user)
        return self.client.get(reverse("intranet:content_index")).context["cards"]

    def _card(self, cards, slug):
        return next((c for c in cards if c["slug"] == slug), None)

    def test_default_icon_and_color(self):
        c = self._card(self._cards(self.manager), "projetos")
        self.assertEqual(c["icon"], "fa-solid fa-diagram-project")
        self.assertTrue(c["color"].startswith("#"))

    def test_fixed_cards_present(self):
        cards = self._cards(self.manager)
        self.assertIsNotNone(self._card(cards, "menu-topo"))
        self.assertIsNotNone(self._card(cards, "acervo-publico"))

    def test_config_overrides_default(self):
        from .models import ContentCardConfig
        ContentCardConfig.objects.create(slug="projetos", label="Meus Projetos",
                                         icon="fa-solid fa-rocket", color="#123456")
        c = self._card(self._cards(self.manager), "projetos")
        self.assertEqual(c["label"], "Meus Projetos")
        self.assertEqual(c["icon"], "fa-solid fa-rocket")
        self.assertEqual(c["color"], "#123456")

    def test_can_customize_only_manager(self):
        self.client.force_login(self.manager)
        self.assertTrue(self.client.get(reverse("intranet:content_index")).context["can_customize"])
        self.client.force_login(self.colab)
        self.assertFalse(self.client.get(reverse("intranet:content_index")).context["can_customize"])

    def test_save_creates_then_updates(self):
        from .models import ContentCardConfig
        self.client.force_login(self.manager)
        url = reverse("intranet:content_card_save")
        r = self.client.post(url, {"slug": "projetos", "label": "P1",
                                   "icon": "fa-solid fa-rocket", "color": "#112233"})
        self.assertEqual(r.status_code, 302)
        cfg = ContentCardConfig.objects.get(slug="projetos")
        self.assertEqual(cfg.label, "P1")
        self.client.post(url, {"slug": "projetos", "label": "P2",
                               "icon": "fa-solid fa-star", "color": "#445566"})
        self.assertEqual(ContentCardConfig.objects.filter(slug="projetos").count(), 1)
        cfg.refresh_from_db()
        self.assertEqual(cfg.label, "P2")

    def test_save_manager_only(self):
        self.client.force_login(self.colab)
        r = self.client.post(reverse("intranet:content_card_save"),
                             {"slug": "projetos", "label": "x"})
        self.assertEqual(r.status_code, 403)

    def test_save_unknown_slug_404(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:content_card_save"), {"slug": "naoexiste"})
        self.assertEqual(r.status_code, 404)

    def test_save_sanitizes_icon_and_color(self):
        from .models import ContentCardConfig
        self.client.force_login(self.manager)
        self.client.post(reverse("intranet:content_card_save"),
                         {"slug": "projetos", "label": "x",
                          "icon": "javascript:evil", "color": "red"})
        cfg = ContentCardConfig.objects.get(slug="projetos")
        self.assertEqual(cfg.icon, "")
        self.assertEqual(cfg.color, "")


class DashboardWidgetsTests(TestCase):
    """Painel estilo Apple: widgets, catálogo, ordem por usuário."""
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("dwgestor", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)
        cls.colab = User.objects.create_user("dwcolab", password="x")
        IntranetAccess.objects.create(user=cls.colab, content_publicacoes=True)
        cls.outsider = User.objects.create_user("dwfora", password="x")

    def _ctx(self, user):
        self.client.force_login(user)
        return self.client.get(reverse("intranet:dashboard")).context

    def _keys(self, lst):
        return [w["key"] for w in lst]

    def test_sanitize_order(self):
        from .dashboard_widgets import sanitize_order
        self.assertEqual(
            sanitize_order(["mural", "xxx", "mural", "panorama"], {"mural", "panorama"}),
            ["mural", "panorama"],
        )

    def test_default_order_when_no_layout(self):
        from .dashboard_widgets import DEFAULT_ORDER
        self.assertEqual(self._keys(self._ctx(self.manager)["enabled"]), DEFAULT_ORDER)

    def test_layout_applies_order(self):
        from .models import DashboardLayout
        DashboardLayout.objects.create(user=self.manager, order=["eventos", "mural"])
        self.assertEqual(self._keys(self._ctx(self.manager)["enabled"]), ["eventos", "mural"])

    def test_hidden_widget_goes_to_catalog(self):
        from .models import DashboardLayout
        DashboardLayout.objects.create(user=self.manager, order=["mural"])
        ctx = self._ctx(self.manager)
        self.assertEqual(self._keys(ctx["enabled"]), ["mural"])
        self.assertIn("panorama", self._keys(ctx["available"]))

    def test_content_widgets_respect_permission(self):
        avail_mgr = self._keys(self._ctx(self.manager)["available"]) + self._keys(self._ctx(self.manager)["enabled"])
        self.assertIn("content:projetos", avail_mgr)
        all_colab = self._keys(self._ctx(self.colab)["available"]) + self._keys(self._ctx(self.colab)["enabled"])
        self.assertIn("content:publicacoes", all_colab)
        self.assertNotIn("content:projetos", all_colab)

    def test_save_upserts_and_sanitizes(self):
        from .models import DashboardLayout
        self.client.force_login(self.manager)
        r = self.client.post(reverse("intranet:dashboard_layout_save"),
                             data=json.dumps({"order": ["eventos", "naoexiste", "mural"]}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])
        self.assertEqual(DashboardLayout.objects.get(user=self.manager).order, ["eventos", "mural"])
        # upsert: segunda chamada atualiza a mesma linha
        self.client.post(reverse("intranet:dashboard_layout_save"),
                         data=json.dumps({"order": ["mural"]}), content_type="application/json")
        self.assertEqual(DashboardLayout.objects.filter(user=self.manager).count(), 1)

    def test_save_colab_cannot_enable_forbidden_content(self):
        from .models import DashboardLayout
        self.client.force_login(self.colab)
        self.client.post(reverse("intranet:dashboard_layout_save"),
                         data=json.dumps({"order": ["mural", "content:projetos"]}),
                         content_type="application/json")
        self.assertEqual(DashboardLayout.objects.get(user=self.colab).order, ["mural"])

    def test_save_user_isolation(self):
        from .models import DashboardLayout
        DashboardLayout.objects.create(user=self.manager, order=["mural"])
        self.client.force_login(self.colab)
        self.client.post(reverse("intranet:dashboard_layout_save"),
                         data=json.dumps({"order": ["eventos"]}), content_type="application/json")
        self.assertEqual(DashboardLayout.objects.get(user=self.manager).order, ["mural"])

    def test_save_requires_intranet(self):
        self.client.force_login(self.outsider)
        r = self.client.post(reverse("intranet:dashboard_layout_save"),
                             data=json.dumps({"order": []}), content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_dashboard_renders(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("intranet:dashboard")).status_code, 200)


class TeamCardsClickableTests(TestCase):
    """Cards de membros da equipe linkam pra edição de quem pode editar 'equipe'."""
    @classmethod
    def setUpTestData(cls):
        from core.models import TeamMember
        cls.m = TeamMember.objects.create(name="Fulano de Tal", role="Bolsista")
        cls.manager = User.objects.create_user("tcgestor", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)

    def test_manager_card_links_to_edit(self):
        self.client.force_login(self.manager)
        html = self.client.get(reverse("intranet:team_list")).content.decode()
        self.assertIn(reverse("intranet:content_edit", args=["equipe", self.m.pk]), html)


class DashboardExtraWidgetsTests(TestCase):
    """Widgets #3: notas rápidas (QuickNote) e links úteis (UserLink), por usuário."""
    @classmethod
    def setUpTestData(cls):
        cls.a = User.objects.create_user("wa", password="x")
        IntranetAccess.objects.create(user=cls.a, menu_repositorio=True)
        cls.b = User.objects.create_user("wb", password="x")
        IntranetAccess.objects.create(user=cls.b, menu_repositorio=True)

    def test_new_widgets_in_catalog(self):
        import intranet.dashboard_widgets as dw
        for k in ("midia-recente", "notas", "links"):
            self.assertIn(k, dw.CORE_WIDGETS)

    def test_quicknote_upsert_per_user(self):
        from .models import QuickNote
        self.client.force_login(self.a)
        self.client.post(reverse("intranet:quicknote_save"), {"body": "Lembrar do seminário"})
        self.assertEqual(QuickNote.objects.get(user=self.a).body, "Lembrar do seminário")
        self.client.post(reverse("intranet:quicknote_save"), {"body": "Texto atualizado"})
        self.assertEqual(QuickNote.objects.count(), 1)
        self.assertEqual(QuickNote.objects.get(user=self.a).body, "Texto atualizado")

    def test_userlink_add_normalizes_scheme_and_isolates_users(self):
        from .models import UserLink
        self.client.force_login(self.a)
        self.client.post(reverse("intranet:userlink_add"), {"label": "FAPESP", "url": "fapesp.br"})
        link = UserLink.objects.get(user=self.a)
        self.assertEqual(link.url, "https://fapesp.br")
        # outro usuário não vê o link
        self.client.force_login(self.b)
        self.assertEqual(UserLink.objects.filter(user=self.b).count(), 0)

    def test_userlink_delete_only_own(self):
        from .models import UserLink
        link = UserLink.objects.create(user=self.a, label="X", url="https://x.com")
        self.client.force_login(self.b)
        self.client.post(reverse("intranet:userlink_delete", args=[link.pk]))
        self.assertTrue(UserLink.objects.filter(pk=link.pk).exists())  # não apagou (não é dono)
        self.client.force_login(self.a)
        self.client.post(reverse("intranet:userlink_delete", args=[link.pk]))
        self.assertFalse(UserLink.objects.filter(pk=link.pk).exists())


class DashboardCustomizationTests(TestCase):
    """Tamanho (cols/rows), cor/ícone por widget e atalhos customizáveis."""
    @classmethod
    def setUpTestData(cls):
        cls.u = User.objects.create_user("cz", password="x")
        IntranetAccess.objects.create(user=cls.u, is_manager=True)

    def setUp(self):
        self.client.force_login(self.u)

    # --- tamanho / cor / ícone por widget ---
    def test_widget_save_persists_span_color_icon(self):
        from .models import DashboardLayout
        r = self.client.post(reverse("intranet:dashboard_widget_save"),
                             data=json.dumps({"key": "atalhos", "cols": 3, "rows": 2,
                                              "color": "#30D158", "icon": "fa-solid fa-star"}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        s = DashboardLayout.objects.get(user=self.u).settings["atalhos"]
        self.assertEqual((s["cols"], s["rows"], s["color"], s["icon"]),
                         (3, 2, "#30D158", "fa-solid fa-star"))

    def test_widget_save_rejects_unknown_key(self):
        self.assertEqual(self.client.post(reverse("intranet:dashboard_widget_save"),
                         data=json.dumps({"key": "nope", "cols": 2}),
                         content_type="application/json").status_code, 400)

    def test_widget_save_clamps_invalid_span(self):
        from .models import DashboardLayout
        self.client.post(reverse("intranet:dashboard_widget_save"),
                         data=json.dumps({"key": "relogio", "cols": 9, "rows": 7}),
                         content_type="application/json")
        s = DashboardLayout.objects.get(user=self.u).settings["relogio"]
        self.assertEqual(s["cols"], 1)  # 9 inválido -> fallback 1
        self.assertEqual(s["rows"], 1)

    def test_descriptor_applies_override_in_context(self):
        from .models import DashboardLayout
        DashboardLayout.objects.create(user=self.u, order=["atalhos"],
                                       settings={"atalhos": {"cols": 3, "rows": 2, "color": "#FF375F"}})
        enabled = self.client.get(reverse("intranet:dashboard")).context["enabled"]
        w = next(x for x in enabled if x["key"] == "atalhos")
        self.assertEqual((w["cols"], w["rows"], w["color"]), (3, 2, "#FF375F"))

    # --- atalhos ---
    def test_shortcuts_default_when_empty(self):
        sc = self.client.get(reverse("intranet:dashboard")).context["user_shortcuts"]
        self.assertEqual([s["label"] for s in sc], ["Projetos", "Eventos", "Arquivos", "Conteúdo"])

    def test_shortcut_add_internal_seeds_defaults_first(self):
        from .models import UserShortcut
        self.client.post(reverse("intranet:shortcut_add"), {"target": "equipe"})
        labels = list(UserShortcut.objects.filter(user=self.u).values_list("label", flat=True))
        self.assertEqual(labels, ["Projetos", "Eventos", "Arquivos", "Conteúdo", "Equipe"])

    def test_shortcut_add_external_normalizes_scheme(self):
        from .models import UserShortcut
        self.client.post(reverse("intranet:shortcut_add"),
                         {"label": "USP", "external_url": "usp.br"})
        s = UserShortcut.objects.get(user=self.u, label="USP")
        self.assertEqual(s.external_url, "https://usp.br")

    def test_shortcut_save_and_delete_scoped_to_owner(self):
        from .models import UserShortcut
        other = User.objects.create_user("oth", password="x")
        IntranetAccess.objects.create(user=other, is_manager=True)
        mine = UserShortcut.objects.create(user=self.u, label="Meu", target="projetos")
        # outro usuário não edita nem apaga o meu
        self.client.force_login(other)
        self.client.post(reverse("intranet:shortcut_save", args=[mine.pk]), {"color": "#FF375F"})
        self.assertNotEqual(UserShortcut.objects.get(pk=mine.pk).color, "#FF375F")
        self.client.post(reverse("intranet:shortcut_delete", args=[mine.pk]))
        self.assertTrue(UserShortcut.objects.filter(pk=mine.pk).exists())
        # dono edita e apaga
        self.client.force_login(self.u)
        self.client.post(reverse("intranet:shortcut_save", args=[mine.pk]), {"color": "#FF375F"})
        self.assertEqual(UserShortcut.objects.get(pk=mine.pk).color, "#FF375F")

    def test_shortcut_reorder(self):
        from .models import UserShortcut
        a = UserShortcut.objects.create(user=self.u, label="A", target="projetos", order=0)
        b = UserShortcut.objects.create(user=self.u, label="B", target="eventos", order=1)
        self.client.post(reverse("intranet:shortcut_reorder"),
                         data=json.dumps({"order": [b.pk, a.pk]}), content_type="application/json")
        self.assertEqual(list(UserShortcut.objects.filter(user=self.u).values_list("label", flat=True)), ["B", "A"])

    # --- navegação nos widgets ---
    def test_calendar_days_and_team_avatars_are_links(self):
        from .models import DashboardLayout
        from core.models import TeamMember
        TeamMember.objects.create(name="Fulano", active=True, order=0)
        DashboardLayout.objects.create(user=self.u, order=["calendario", "equipe"])
        h = self.client.get(reverse("intranet:dashboard")).content.decode()
        self.assertIn(reverse("intranet:calendar"), h)          # calendário clicável
        # avatar leva à edição do membro (gestor pode editar 'equipe')
        self.assertIn("/intranet/conteudo/equipe/", h)


class AppWidgetsTests(TestCase):
    """Widgets estilo app: relógio analógico, calculadora e Notes (completo)."""
    @classmethod
    def setUpTestData(cls):
        cls.a = User.objects.create_user("na", password="x")
        IntranetAccess.objects.create(user=cls.a, is_manager=True)
        cls.b = User.objects.create_user("nb", password="x")
        IntranetAccess.objects.create(user=cls.b, is_manager=True)

    def setUp(self):
        self.client.force_login(self.a)

    # --- catálogo ---
    def test_new_app_widgets_in_catalog(self):
        import intranet.dashboard_widgets as dw
        for k in ("relogio-analogico", "calculadora", "notes"):
            self.assertIn(k, dw.CORE_WIDGETS)

    # --- modelo ---
    def test_note_defaults_and_ordering_pinned_first(self):
        from .models import Note
        old = Note.objects.create(user=self.a, title="Antiga", body="x")
        new = Note.objects.create(user=self.a, title="Nova", body="y")
        pinned = Note.objects.create(user=self.a, title="Fixada", body="z", pinned=True)
        self.assertFalse(old.pinned)
        self.assertFalse(old.show_in_quick)
        self.assertIsNone(old.trashed_at)
        labels = list(Note.objects.filter(user=self.a).values_list("title", flat=True))
        self.assertEqual(labels[0], "Fixada")  # fixada vem primeiro

    # --- endpoints ---
    def test_note_create_returns_id_scoped_to_user(self):
        from .models import Note
        r = self.client.post(reverse("intranet:note_create"))
        self.assertEqual(r.status_code, 200)
        nid = r.json()["id"]
        n = Note.objects.get(pk=nid)
        self.assertEqual(n.user, self.a)

    def test_note_save_autosaves_title_body_owner_only(self):
        from .models import Note
        n = Note.objects.create(user=self.a, title="", body="")
        self.client.post(reverse("intranet:note_save", args=[n.pk]),
                         {"title": "Reunião", "body": "- [ ] ligar\n- [x] enviar e-mail"})
        n.refresh_from_db()
        self.assertEqual(n.title, "Reunião")
        self.assertIn("- [x] enviar", n.body)
        # outro usuário não salva na minha nota
        self.client.force_login(self.b)
        self.client.post(reverse("intranet:note_save", args=[n.pk]), {"title": "HACK", "body": "x"})
        n.refresh_from_db()
        self.assertEqual(n.title, "Reunião")

    def test_note_snippet_strips_checklist_markers(self):
        from .models import Note
        n = Note.objects.create(user=self.a, body="- [x] feito\n- [ ] pendente")
        self.assertEqual(n.snippet(), "feito pendente")

    def test_note_flag_toggles_pinned_and_quick(self):
        from .models import Note
        n = Note.objects.create(user=self.a, title="N")
        self.client.post(reverse("intranet:note_flag", args=[n.pk]), {"pinned": "1"})
        n.refresh_from_db(); self.assertTrue(n.pinned)
        self.client.post(reverse("intranet:note_flag", args=[n.pk]), {"pinned": "0", "quick": "1"})
        n.refresh_from_db()
        self.assertFalse(n.pinned)
        self.assertTrue(n.show_in_quick)

    def test_note_trash_restore_delete(self):
        from .models import Note
        n = Note.objects.create(user=self.a, title="N")
        self.client.post(reverse("intranet:note_trash", args=[n.pk]))
        n.refresh_from_db(); self.assertIsNotNone(n.trashed_at)
        self.client.post(reverse("intranet:note_restore", args=[n.pk]))
        n.refresh_from_db(); self.assertIsNone(n.trashed_at)
        self.client.post(reverse("intranet:note_delete", args=[n.pk]))
        self.assertFalse(Note.objects.filter(pk=n.pk).exists())

    def test_note_delete_owner_only(self):
        from .models import Note
        n = Note.objects.create(user=self.a, title="N")
        self.client.force_login(self.b)
        self.client.post(reverse("intranet:note_delete", args=[n.pk]))
        self.assertTrue(Note.objects.filter(pk=n.pk).exists())

    def test_notes_data_lists_own_notes_with_trashed_flag(self):
        from .models import Note
        Note.objects.create(user=self.a, title="Ativa")
        t = Note.objects.create(user=self.a, title="Lixo")
        t.trashed_at = timezone.now(); t.save()
        Note.objects.create(user=self.b, title="De outro")
        data = self.client.get(reverse("intranet:notes_data")).json()["notes"]
        titles = {n["title"]: n["trashed"] for n in data}
        self.assertEqual(titles, {"Ativa": False, "Lixo": True})  # só do usuário a

    # --- integração com Notas rápidas + tile ---
    def test_quick_pinned_notes_in_context_only_flagged_active(self):
        from .models import Note, DashboardLayout
        Note.objects.create(user=self.a, title="No painel", show_in_quick=True)
        Note.objects.create(user=self.a, title="Comum")
        trashed = Note.objects.create(user=self.a, title="Marcada mas na lixeira", show_in_quick=True)
        trashed.trashed_at = timezone.now(); trashed.save()
        DashboardLayout.objects.create(user=self.a, order=["notas", "notes"])
        ctx = self.client.get(reverse("intranet:dashboard")).context
        quick_titles = [n.title for n in ctx["quick_pinned"]]
        self.assertEqual(quick_titles, ["No painel"])

    def test_notes_tile_renders_recent_and_opens_app(self):
        from .models import Note, DashboardLayout
        Note.objects.create(user=self.a, title="Primeira nota")
        DashboardLayout.objects.create(user=self.a, order=["notes", "calculadora"])
        h = self.client.get(reverse("intranet:dashboard")).content.decode()
        self.assertIn("Primeira nota", h)
        self.assertIn('data-openapp="notes"', h)       # tile abre o app Notes
        self.assertIn('data-openapp="calc"', h)        # calculadora abre o app
