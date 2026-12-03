import uuid
from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('cars', '0003_expand_catalogue'),
        ('orders', '0001_initial'),
        ('payments', '0002_archive_legacy_payment'),
        ('users', '0003_expand_user'),
    ]

    operations = [
        # Legacy orders contain only a UUID and timestamps, so retain the original rows.
        migrations.AlterModelTable(
            name='order',
            table='orders_order_legacy',
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(
                    name='Order',
                ),
            ],
        ),
        migrations.CreateModel(
            name='RentalOrder',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('deleted_at', models.DateTimeField(blank=True, null=True)),
                ('renter', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='rental_orders',
                    to=settings.AUTH_USER_MODEL,
                )),
                ('car', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='rental_orders',
                    to='cars.car',
                )),
                ('starts_at', models.DateTimeField()),
                ('ends_at', models.DateTimeField()),
                ('billable_days', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ('price_per_day', models.DecimalField(
                    decimal_places=2,
                    max_digits=12,
                    validators=[django.core.validators.MinValueValidator(Decimal('0.00'))],
                )),
                ('total_amount', models.DecimalField(
                    decimal_places=2,
                    max_digits=12,
                    validators=[django.core.validators.MinValueValidator(Decimal('0.00'))],
                )),
                ('currency', models.CharField(max_length=3, validators=[django.core.validators.MinLengthValidator(3)])),
                ('pickup_location', models.TextField()),
                ('status', models.CharField(
                    choices=[
                        ('pending', 'Pending'),
                        ('confirmed', 'Confirmed'),
                        ('active', 'Active'),
                        ('completed', 'Completed'),
                        ('cancelled', 'Cancelled'),
                        ('expired', 'Expired'),
                    ],
                    default='pending',
                    max_length=20,
                )),
                ('hold_expires_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={
                'ordering': ['-created_at'],
                'constraints': [
                    models.CheckConstraint(
                        condition=models.Q(ends_at__gt=models.F('starts_at')),
                        name='rental_order_ends_after_start',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(billable_days__gt=0),
                        name='rental_order_positive_days',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(price_per_day__gte=0, total_amount__gte=0),
                        name='rental_order_nonnegative_prices',
                    ),
                ],
            },
        ),
    ]
