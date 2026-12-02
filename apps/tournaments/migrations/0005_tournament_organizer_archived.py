from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("tournaments", "0004_publicationcreditgrant_publicationcredituse_and_more")]
    operations = [migrations.AddField(model_name="tournament", name="organizer_archived", field=models.BooleanField(default=False))]
