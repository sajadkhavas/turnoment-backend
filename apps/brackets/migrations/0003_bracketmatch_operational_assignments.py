from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("brackets","0002_bracketmatch_official_match_bracketmatch_placement_and_more"),("gaming_resources","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.AddField(model_name="bracketmatch",name="station",field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name="assigned_matches",to="gaming_resources.station")),
        migrations.AddField(model_name="bracketmatch",name="referee",field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="refereed_bracket_matches",to=settings.AUTH_USER_MODEL)),
        migrations.AddField(model_name="bracketmatch",name="paused",field=models.BooleanField(default=False)),
    ]
