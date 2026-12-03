from itertools import batched

from django.db import migrations, models
from django.utils import timezone


def backfill_user_details(apps, schema_editor):
    User = apps.get_model("users", "CustomUser")
    users = User.objects.using(schema_editor.connection.alias)
    users.update(date_joined=models.F("created_at"))

    for batch in batched(users.only("first_name").order_by("pk").iterator(), 500):
        for user in batch:
            names = user.first_name.split(maxsplit=1)
            user.first_name = names[0] if names else ""
            user.last_name = names[1] if len(names) == 2 else ""
        users.bulk_update(batch, ["first_name", "last_name"])


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_customuser_created_at_customuser_deleted_at_and_more"),
    ]

    operations = [
        migrations.RenameField("customuser", "full_name", "first_name"),
        migrations.AlterField("customuser", "first_name", models.CharField(blank=True, max_length=150)),
        migrations.AddField("customuser", "last_name", models.CharField(blank=True, max_length=150)),
        migrations.AddField(
            "customuser", "phone", models.CharField(blank=True, max_length=32, null=True, unique=True),
        ),
        migrations.AddField(
            "customuser",
            "preferred_language",
            models.CharField(
                choices=[("en", "English"), ("ru", "Russian"), ("kk", "Kazakh")], default="en", max_length=2,
            ),
        ),
        migrations.AddField("customuser", "date_joined", models.DateTimeField(default=timezone.now)),
        migrations.RunPython(backfill_user_details),
    ]
