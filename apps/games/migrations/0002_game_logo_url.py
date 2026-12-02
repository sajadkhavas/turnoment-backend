from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("games", "0001_initial")]
    operations = [
        migrations.AddField(
            model_name="game", name="logo_url",
            field=models.URLField(max_length=2048, blank=True),
        ),
    ]
