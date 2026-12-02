import pytest
from django.core.exceptions import ValidationError,PermissionDenied

from apps.gaming_resources.models import Equipment,Station
from apps.tournaments.tests.test_organizer import setup,prepare_bracket
from apps.brackets.organizer import assign_match,change_match


def test_station_conflict_pause_and_resume_are_real_persistent_operations(setup):
    event,_=prepare_bracket(setup,4)
    first,second=list(event.bracket_rounds.first().matches.order_by("position"))
    equipment=Equipment.objects.create(center=setup[4],label="PS5")
    station=Station.objects.create(center=setup[4],equipment=equipment,code="A1")
    for entry in [first,second]:
        match=entry.official_match
        assign_match(setup[0],entry.pk,str(match.revision),station.pk,setup[0].pk)
    match=first.official_match;match.refresh_from_db()
    change_match(setup[0],first.pk,"start",str(match.revision));match.refresh_from_db()
    other=second.official_match;other.refresh_from_db()
    with pytest.raises(ValidationError,match="busy"):
        change_match(setup[0],second.pk,"start",str(other.revision))
    change_match(setup[0],first.pk,"pause",str(match.revision));match.refresh_from_db()
    first.refresh_from_db();assert first.paused
    with pytest.raises(ValidationError,match="Resume"):
        change_match(setup[0],first.pk,"finish",str(match.revision))
    change_match(setup[0],first.pk,"resume",str(match.revision));match.refresh_from_db()
    change_match(setup[0],first.pk,"finish",str(match.revision))
    change_match(setup[0],second.pk,"start",str(other.revision))


def test_assignment_checks_revision_membership_and_permission(setup):
    event,_=prepare_bracket(setup,2)
    entry=event.bracket_rounds.first().matches.get()
    revision=str(entry.official_match.revision)
    with pytest.raises(PermissionDenied):
        assign_match(setup[2],entry.pk,revision,None,None)
    with pytest.raises(ValidationError,match="active center member"):
        assign_match(setup[0],entry.pk,revision,None,setup[2].pk)
    assign_match(setup[0],entry.pk,revision,None,setup[0].pk)
    with pytest.raises(ValidationError,match="revision"):
        assign_match(setup[0],entry.pk,revision,None,None)


@pytest.mark.django_db(transaction=True)
def test_two_tournaments_cannot_start_on_the_same_station_concurrently(setup):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connections
    from django.utils import timezone
    from datetime import timedelta
    from apps.tournaments.organizer_services import create_tournament
    from apps.tournaments.tests.test_organizer import values
    from apps.tournaments.services import transition_tournament
    from apps.registrations.models import Registration
    from apps.checkins.models import CheckIn
    from apps.brackets.organizer import seed
    first,players=prepare_bracket(setup,2)
    second=create_tournament(setup[0],setup[4].pk,values(setup[5]))
    second.published=True;second.commission_state="paid";second.lifecycle="check_in";second.starts_at=timezone.now()-timedelta(minutes=1);second.save()
    ids=[]
    for old in players:
        reg=Registration.objects.create(tournament=second,user_id=old.user_id)
        CheckIn.objects.create(registration=reg);ids.append(str(reg.pk))
    seed(setup[0],second.pk,ids);transition_tournament(second.pk,"in_progress")
    equipment=Equipment.objects.create(center=setup[4],label="Concurrency station")
    station=Station.objects.create(center=setup[4],equipment=equipment,code="ONE")
    entries=[first.bracket_rounds.first().matches.get(),second.bracket_rounds.first().matches.get()]
    commands=[]
    for entry in entries:
        assign_match(setup[0],entry.pk,str(entry.official_match.revision),station.pk,None)
        entry.official_match.refresh_from_db();commands.append((entry.pk,str(entry.official_match.revision)))
    def run(command):
        try:
            change_match(setup[0],command[0],"start",command[1]);return True
        except ValidationError:
            return False
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(run,commands))
    assert sorted(results)==[False,True]
    assert station.assigned_matches.filter(official_match__state="live").count()==1
