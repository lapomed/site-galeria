from django.db import migrations

# Lógica inline (migration auto-contida): NÃO importar de intranet.models,
# para o estado histórico não depender do código vivo (evita drift/quebra de deploy).
_DEFAULT_STATUS_LABELS = [
    {"key": "todo", "title": "A fazer", "color": "#6b7280", "is_done": False},
    {"key": "doing", "title": "Fazendo", "color": "#f0c300", "is_done": False},
    {"key": "done", "title": "Concluído", "color": "#3f7d5c", "is_done": True},
]


def forward(apps, schema_editor):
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
    for i, spec in enumerate(_DEFAULT_STATUS_LABELS):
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
        Item.objects.filter(pk=item.pk).update(created_at=task.created_at)


def backward(apps, schema_editor):
    Board = apps.get_model("intranet", "Board")
    Board.objects.filter(slug="tarefas-gerais").delete()  # cascata remove grupos/itens/labels


class Migration(migrations.Migration):

    dependencies = [
        ("intranet", "0005_board_group_item_update_statuslabel"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
