import uuid

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def populate_legacy_cars(apps, schema_editor):
    alias = schema_editor.connection.alias
    cars = apps.get_model("cars", "Car").objects.using(alias)
    if not cars.exists():
        return

    brand = apps.get_model("cars", "Brand").objects.using(alias).create(name="Unknown")
    city = apps.get_model("cars", "City").objects.using(alias).create(
        slug="unknown",
        name_en="Unknown",
        name_ru="Неизвестно",
        name_kk="Белгісіз",
    )
    category, _ = apps.get_model("categories", "Category").objects.using(alias).get_or_create(
        slug="uncategorized",
        defaults={
            "name_en": "Uncategorized",
            "name_ru": "Без категории",
            "name_kk": "Санатсыз",
        },
    )
    cars.update(city_id=city.pk, category_id=category.pk)
    cars.filter(is_available=False).update(status="inactive")
    model_names = list(cars.order_by().values_list("legacy_model", flat=True).distinct())
    car_models = apps.get_model("cars", "CarModel").objects.using(alias)
    for name in model_names:
        car_model = car_models.create(brand=brand, name=name)
        cars.filter(legacy_model=name).update(model_id=car_model.pk)

    schema_editor.connection.check_constraints()


class Migration(migrations.Migration):
    dependencies = [
        ("cars", "0002_remove_car_id_remove_car_make_car_car_id"),
        ("categories", "0001_initial"),
        ("users", "0003_expand_user"),
    ]

    operations = [
        migrations.CreateModel(
            name="Brand",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("name", models.CharField(max_length=100, unique=True)),
            ],
            options={"ordering": ("name",)},
        ),
        migrations.CreateModel(
            name="CarModel",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("name", models.CharField(max_length=100)),
                ("brand", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="car_models", to="cars.brand")),
            ],
            options={
                "ordering": ("brand__name", "name"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("brand", "name"), name="cars_unique_model_name_per_brand"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="City",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("slug", models.SlugField(max_length=100, unique=True)),
                ("name_en", models.CharField(max_length=100)),
                ("name_ru", models.CharField(max_length=100)),
                ("name_kk", models.CharField(max_length=100)),
            ],
            options={"ordering": ("name_en",), "verbose_name_plural": "cities"},
        ),
        migrations.RenameField("car", "model", "legacy_model"),
        migrations.RenameField("car", "description", "description_en"),
        migrations.AlterField("car", "description_en", models.TextField(blank=True, null=True)),
        migrations.AlterField("car", "price_per_day", models.DecimalField(decimal_places=2, max_digits=12)),
        migrations.AlterField(
            "car",
            "owner",
            models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField("car", "vin", models.CharField(blank=True, max_length=17, null=True, unique=True)),
        migrations.AddField("car", "color", models.CharField(default="Unknown", max_length=50), preserve_default=False),
        migrations.AddField("car", "transmission", models.CharField(default="unknown", max_length=20), preserve_default=False),
        migrations.AddField("car", "fuel_type", models.CharField(default="unknown", max_length=20), preserve_default=False),
        migrations.AddField("car", "seats", models.PositiveSmallIntegerField(default=0), preserve_default=False),
        migrations.AddField("car", "mileage_km", models.PositiveIntegerField(default=0), preserve_default=False),
        migrations.AddField("car", "currency", models.CharField(default="XXX", max_length=3), preserve_default=False),
        migrations.AddField("car", "pickup_address", models.TextField(default="Unknown"), preserve_default=False),
        migrations.AddField("car", "description_ru", models.TextField(blank=True, null=True)),
        migrations.AddField("car", "description_kk", models.TextField(blank=True, null=True)),
        migrations.AddField("car", "status", models.CharField(default="active", max_length=20)),
        migrations.AddField(
            "car",
            "category",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to="categories.category",
            ),
        ),
        migrations.AddField(
            "car",
            "model",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to="cars.carmodel",
            ),
        ),
        migrations.AddField(
            "car",
            "city",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to="cars.city",
            ),
        ),
        migrations.RunPython(populate_legacy_cars),
        migrations.RemoveField("car", "legacy_model"),
        migrations.RemoveField("car", "is_available"),
        migrations.AlterField(
            "car",
            "category",
            models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to="categories.category",
            ),
        ),
        migrations.AlterField(
            "car",
            "model",
            models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to="cars.carmodel",
            ),
        ),
        migrations.AlterField(
            "car",
            "city",
            models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="cars",
                to="cars.city",
            ),
        ),
        migrations.CreateModel(
            name="CarPhoto",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "image",
                    models.FileField(
                        max_length=255,
                        upload_to="cars/photos/",
                        validators=[
                            django.core.validators.FileExtensionValidator(
                                allowed_extensions=("avif", "gif", "jpeg", "jpg", "png", "webp"),
                            ),
                        ],
                    ),
                ),
                ("position", models.PositiveSmallIntegerField()),
                ("car", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="photos", to="cars.car")),
            ],
            options={
                "ordering": ("position",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("car", "position"), name="cars_unique_photo_position_per_car"
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="AvailabilityBlock",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("starts_at", models.DateTimeField()),
                ("ends_at", models.DateTimeField()),
                ("reason", models.CharField(max_length=30)),
                ("car", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="availability_blocks", to="cars.car")),
            ],
            options={
                "ordering": ("starts_at",),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(ends_at__gt=models.F("starts_at")),
                        name="cars_availability_end_after_start",
                        violation_error_message="The end time must be after the start time.",
                    ),
                ],
            },
        ),
    ]
