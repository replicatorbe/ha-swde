"""Lecture des pages."""

from datetime import UTC, datetime

import pytest

from custom_components.swde.parser import LayoutError, parse_active, parse_detail

from .conftest import Item


def test_only_ongoing_incidents(site):
    site.items = [Item(1), Item(2, status="solved"), Item(3, kind="chantier")]
    (incident,) = parse_active(site.works())
    assert (incident.id, incident.latitude, incident.localities) == (1, 50.44, ("Malmedy",))
    assert incident.start == datetime(2026, 12, 23, 7, 23, 29, tzinfo=UTC)


def test_no_incident(site):
    assert parse_active(site.works()) == []


def test_layout_changed(site):
    with pytest.raises(LayoutError):
        parse_active("<html><body>Maintenance</body></html>")
    site.items = [Item(1, status="nouveau")]
    with pytest.raises(LayoutError):
        parse_active(site.works())
    site.items = [Item(1)]
    with pytest.raises(LayoutError):
        parse_detail("<html><body><h1>Oups</h1></body></html>", parse_active(site.works())[0])


@pytest.mark.parametrize(
    ("listed", "start", "end", "expected"),
    [
        # Hiver : la page de détail dit 16:30 « Z » pour 16:30 à Bruxelles.
        ("2026-12-23T07:23:29Z", "2026-12-23T08:23:29Z", "2026-12-23T16:30:00Z", (15, 30)),
        # Été : deux heures d'écart.
        ("2026-07-01T06:00:00Z", "2026-07-01T08:00:00Z", "2026-07-01T16:30:00Z", (14, 30)),
        # Le jour où le site étiquette bien ses heures, elles sont prises telles quelles.
        ("2026-12-23T07:23:29Z", "2026-12-23T07:23:29Z", "2026-12-23T15:30:00Z", (15, 30)),
    ],
)
def test_hours(site, listed, start, end, expected):
    item = Item(1, listed_start=listed, detail_start=start, detail_end=end)
    site.items = [item]
    incident = parse_detail(item.detail, parse_active(site.works())[0])
    utc = incident.end.astimezone(UTC)
    assert (utc.hour, utc.minute) == expected
    assert incident.start == datetime.fromisoformat(listed)


def test_detail(site):
    item = Item(7, locality="<style>p{}</style><ul><li>Malmedy</li><li>Bellevaux </li></ul>", detail_end=None)
    site.items, site.with_map = [item], False
    (listed,) = parse_active(site.works())
    assert listed.id is None
    incident = parse_detail(item.detail, listed)
    assert incident.id == 7 and incident.end is None
    assert incident.title == "4960 Malmedy : Une intervention n° 7"
    assert incident.localities == ("Malmedy", "Bellevaux")
    assert incident.disturbances == ("Coupure d’eau", "Baisse de pression")
    assert (incident.streets, incident.summary) == (
        ("de la Mainry", "Rue Haute", "Rue Basse"),
        "réparation fuite conduite",
    )
