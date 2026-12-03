import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Category",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("slug", models.SlugField(max_length=100, unique=True)),
                ("name_en", models.CharField(max_length=100)),
                ("name_ru", models.CharField(max_length=100)),
                ("name_kk", models.CharField(max_length=100)),
                ("description_en", models.TextField(blank=True, null=True)),
                ("description_ru", models.TextField(blank=True, null=True)),
                ("description_kk", models.TextField(blank=True, null=True)),
            ],
            options={"ordering": ("name_en",), "verbose_name_plural": "categories"},
        ),
    ]
