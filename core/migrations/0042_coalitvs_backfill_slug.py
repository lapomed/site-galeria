from django.db import migrations
from django.utils.text import slugify


def backfill_slugs(apps, schema_editor):
    CoalitvsMember = apps.get_model('core', 'CoalitvsMember')
    taken = set(
        CoalitvsMember.objects.exclude(slug='').exclude(slug__isnull=True)
        .values_list('slug', flat=True)
    )
    for m in CoalitvsMember.objects.filter(slug__in=['', None]).order_by('pk'):
        base = slugify(m.name)[:200] or "pesquisador"
        slug = base
        i = 2
        while slug in taken:
            slug = f"{base}-{i}"
            i += 1
        m.slug = slug
        taken.add(slug)
        m.save(update_fields=['slug'])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0041_homevideosection_poster'),
    ]

    operations = [
        migrations.RunPython(backfill_slugs, noop),
    ]
