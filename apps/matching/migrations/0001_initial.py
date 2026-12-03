import uuid

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('cars', '0003_expand_catalogue'),
        ('categories', '0001_initial'),
        ('users', '0003_expand_user'),
    ]

    operations = [
        migrations.CreateModel(
            name='MatchingPreference',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('deleted_at', models.DateTimeField(blank=True, null=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='matching_preferences', to=settings.AUTH_USER_MODEL)),
                ('city', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='matching_preferences', to='cars.city')),
                ('category', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='matching_preferences', to='categories.category')),
                ('brand', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='matching_preferences', to='cars.brand')),
                ('name', models.CharField(max_length=100)),
                ('min_daily_price', models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ('max_daily_price', models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True, validators=[django.core.validators.MinValueValidator(0)])),
                ('min_year', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('min_seats', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('transmission', models.CharField(blank=True, max_length=20, null=True)),
                ('fuel_type', models.CharField(blank=True, max_length=20, null=True)),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('user', 'name'), name='matching_unique_user_name'), models.CheckConstraint(condition=models.Q(('max_daily_price__gte', 0), ('min_daily_price__gte', 0), ('min_daily_price__lte', models.F('max_daily_price'))), name='matching_valid_daily_prices', violation_error_message='Enter nonnegative prices and a maximum at least as high as the minimum.')],
            },
        ),
    ]
