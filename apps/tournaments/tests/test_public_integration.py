from rest_framework.test import APIClient

from .test_organizer import setup as setup


def test_published_inventory_connects_home_game_and_center_without_private_data(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    client = APIClient()
    assert client.get("/api/v1/discovery/home/").data["featuredTournaments"] == []
    tournament.published = True
    tournament.commission_state = "paid"
    tournament.lifecycle = "registration_open"
    tournament.save()
    home = client.get("/api/v1/discovery/home/").data
    assert home["stats"]["openOrUpcomingTournaments"] == 1
    assert home["featuredTournaments"][0]["tournamentId"] == str(tournament.pk)
    assert home["featuredTournaments"][0]["entryFee"] == 100000  # public home is TOMAN
    assert home["finder"]["cities"][0]["label"] == center.city.name
    detail = client.get(f"/api/v1/games/{game.slug}/").data
    assert detail["stats"]["openTournamentCount"] == 1
    assert detail["tournaments"][0]["id"] == str(tournament.pk)
    assert detail["centers"][0]["id"] == center.public_id
    venue = client.get(f"/api/v1/centers/{center.public_id}/").data
    assert venue["upcomingTournamentCount"] == 1
    assert venue["tournaments"][0]["tournamentId"] == str(tournament.pk)
    assert len(client.get("/api/v1/tournaments/?status=open").data["items"]) == 1
    for payload in [home, detail, venue]:
        assert "bankReference" not in str(payload)
        assert "image_bytes" not in str(payload)
        assert owner.phone not in str(payload)
    center.publication_state = "hidden"
    center.save()
    assert client.get("/api/v1/discovery/home/").data["featuredTournaments"] == []
    assert client.get(f"/api/v1/games/{game.slug}/").data["tournaments"] == []
    assert client.get(f"/api/v1/centers/{center.public_id}/").status_code == 404
    assert client.get(f"/api/v1/tournaments/{tournament.slug}/").status_code == 404
    assert client.get("/api/v1/tournaments/").data["items"] == []


def test_completed_and_unpublished_events_not_counted_as_upcoming(setup):
    owner, player, outsider, operator, center, game, tournament = setup
    tournament.published = True
    tournament.commission_state = "paid"
    tournament.lifecycle = "completed"
    tournament.save()
    client = APIClient()
    assert client.get("/api/v1/discovery/home/").data["stats"]["openOrUpcomingTournaments"] == 0
    assert client.get(f"/api/v1/centers/{center.public_id}/").data["upcomingTournamentCount"] == 0
    assert client.get(f"/api/v1/games/{game.slug}/").data["tournaments"] == []
