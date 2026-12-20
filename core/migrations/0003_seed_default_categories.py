from django.db import migrations


DEFAULT_CATEGORIES = (
    'Music',
    'Dance',
    'Sports',
    'Technology',
    'Education',
    'Cultural',
    'Entertainment',
    'Business',
    'Food',
    'Art',
)


def create_default_categories(apps, schema_editor):
    EventCategory = apps.get_model('core', 'EventCategory')
    for name in DEFAULT_CATEGORIES:
        EventCategory.objects.get_or_create(name=name)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_alter_user_managers'),
    ]

    operations = [
        migrations.RunPython(create_default_categories, migrations.RunPython.noop),
    ]
