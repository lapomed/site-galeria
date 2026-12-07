from django.db import migrations


def forward(apps, schema_editor):
    from intranet.models import seed_default_board
    seed_default_board(apps)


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
