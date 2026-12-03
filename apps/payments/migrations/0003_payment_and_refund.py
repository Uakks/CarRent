import uuid
from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('orders', '0002_rental_order'),
        ('payments', '0002_archive_legacy_payment'),
    ]

    operations = [
        migrations.CreateModel(
            name='Payment',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('deleted_at', models.DateTimeField(blank=True, null=True)),
                ('order', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='payments',
                    to='orders.rentalorder',
                )),
                ('amount', models.DecimalField(
                    decimal_places=2,
                    max_digits=12,
                    validators=[django.core.validators.MinValueValidator(Decimal('0.00'))],
                )),
                ('currency', models.CharField(max_length=3, validators=[django.core.validators.MinLengthValidator(3)])),
                ('provider', models.CharField(default='manual', max_length=50)),
                ('provider_payment_id', models.CharField(blank=True, max_length=150, null=True)),
                ('idempotency_key', models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ('status', models.CharField(
                    choices=[
                        ('pending', 'Pending'),
                        ('paid', 'Paid'),
                        ('failed', 'Failed'),
                        ('cancelled', 'Cancelled'),
                    ],
                    default='pending',
                    max_length=20,
                )),
                ('start_datetime', models.DateTimeField(blank=True, null=True)),
                ('paid_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={
                'ordering': ['-created_at'],
                'constraints': [
                    models.UniqueConstraint(
                        fields=('provider', 'provider_payment_id'), name='payment_unique_provider_id'
                    ),
                    models.CheckConstraint(
                        condition=models.Q(amount__gte=0), name='payment_nonnegative_amount'
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name='Refund',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('deleted_at', models.DateTimeField(blank=True, null=True)),
                ('payment', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='refunds',
                    to='payments.payment',
                )),
                ('amount', models.DecimalField(
                    decimal_places=2,
                    max_digits=12,
                    validators=[django.core.validators.MinValueValidator(Decimal('0.01'))],
                )),
                ('provider_refund_id', models.CharField(blank=True, max_length=150, null=True)),
                ('idempotency_key', models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ('reason', models.CharField(max_length=30)),
                ('status', models.CharField(
                    choices=[
                        ('pending', 'Pending'),
                        ('succeeded', 'Succeeded'),
                        ('failed', 'Failed'),
                        ('cancelled', 'Cancelled'),
                    ],
                    default='pending',
                    max_length=20,
                )),
            ],
            options={
                'ordering': ['-created_at'],
                'constraints': [
                    models.UniqueConstraint(
                        fields=('payment', 'provider_refund_id'), name='refund_unique_provider_id'
                    ),
                    models.CheckConstraint(
                        condition=models.Q(amount__gt=0), name='refund_positive_amount'
                    ),
                ],
            },
        ),
    ]
