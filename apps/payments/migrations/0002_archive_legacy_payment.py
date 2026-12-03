from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("payments", "0001_initial")]

    operations = [
        # Index names are schema-wide, including after a table rename.
        migrations.AlterField(
            model_name="payment",
            name="order",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="payments",
                to="orders.order",
                verbose_name="Order",
            ),
        ),
        migrations.AlterModelTable(name="payment", table="payments_payment_legacy"),
        migrations.SeparateDatabaseAndState(
            state_operations=[migrations.DeleteModel(name="Payment")],
        ),
    ]
