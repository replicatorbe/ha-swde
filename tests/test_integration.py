"""L'intégration entière, contre le faux site."""

from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant import config_entries
from homeassistant.components.blueprint import models
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from .conftest import Item

EVENT = "event.swde_4960_incident_change"
MAIN = "binary_sensor.swde_4960_ongoing_incident"
ERROR = "binary_sensor.swde_4960_read_error"
COUNT = "sensor.swde_4960_number_of_incidents"


@pytest.fixture
async def run(hass, entry, aioclient_mock, site, freezer, monkeypatch):
    """Avance le temps, avec le site dans son état du moment."""
    freezer.move_to("2026-12-23T12:00:00+00:00")

    async def pause(seconds):
        freezer.tick(timedelta(seconds=seconds))  # l'horloge figée n'avancerait jamais seule

    monkeypatch.setattr("custom_components.swde.event.sleep", pause)
    seen = []

    async def start():
        site.serve(aioclient_mock)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    async def after(minutes=16, down=None, broken_details=()):
        site.serve(aioclient_mock, broken_details=broken_details)
        if down:
            aioclient_mock.clear_requests()
            aioclient_mock.get("https://www.swde.be/fr/works?text=4960", **down)
        freezer.tick(timedelta(minutes=minutes))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    def announced():
        """Les annonces depuis le dernier appel."""
        new = [
            (e.data["new_state"].attributes["event_type"], e.data["new_state"].attributes["id"])
            for e in changes
            if e.data["entity_id"] == EVENT and e.data["new_state"] and e.data["new_state"].attributes.get("event_type")
        ]
        fresh = new[len(seen) :]
        seen.extend(fresh)
        return fresh

    changes = async_capture_events(hass, "state_changed")
    return start, after, announced


async def test_life_of_incidents(hass, run, site):
    start, after, announced = run
    site.items = [Item(1)]
    await start()
    assert hass.states.get(MAIN).state == "on" and announced() == []  # déjà en cours : pas une nouvelle

    site.items = [Item(1), Item(2, listed_start="2026-12-23T11:00:00Z"), Item(3, listed_start="2026-12-23T10:00:00Z")]
    await after()
    assert sorted(announced()) == [("new_incident", 2), ("new_incident", 3)]
    assert hass.states.get(COUNT).state == "3"
    assert [i["id"] for i in hass.states.get(COUNT).attributes["incidents"]] == [2, 3, 1]
    assert hass.states.get("sensor.swde_4960_latest_incident").state.endswith("n° 2")
    assert hass.states.get("sensor.swde_4960_expected_end").state == "2026-12-23T15:30:00+00:00"
    assert hass.states.get("sensor.swde_4960_disturbance").state == "Coupure d’eau, Baisse de pression"

    await after()
    assert announced() == []

    site.items = [Item(1, status="solved")]
    await after()
    assert sorted(announced()) == [("resolved_incident", 1), ("resolved_incident", 2), ("resolved_incident", 3)]
    assert hass.states.get(EVENT).attributes["disturbances"] == ["Coupure d’eau", "Baisse de pression"]
    assert hass.states.get(MAIN).state == "off"
    assert hass.states.get("sensor.swde_4960_latest_incident").state == "unknown"


async def test_unreadable_detail_waits(hass, run, site):
    start, after, announced = run
    site.items = [Item(1)]
    await start()
    site.items = [Item(2)]
    await after(broken_details=[2])
    # L'incident compte déjà, mais il n'est annoncé qu'avec sa fin prévue ;
    # et rien n'est déclaré résolu sur une lecture incomplète.
    assert hass.states.get(MAIN).state == "on" and announced() == []
    await after()
    assert sorted(announced()) == [("new_incident", 2), ("resolved_incident", 1)]


async def test_site_down(hass, run, site, aioclient_mock, caplog):
    start, after, announced = run
    site.items = [Item(1)]
    await start()

    def warnings():
        return sum(r.levelname == "WARNING" and r.name.startswith("custom_components.swde") for r in caplog.records)

    down = {"status": 503}
    await after(down=down)
    assert hass.states.get(MAIN).state == "on" and hass.states.get(ERROR).state == "on"
    assert "503" in hass.states.get(ERROR).attributes["message"]
    await after(16, down=down)
    assert aioclient_mock.call_count == 0  # une heure de repos après un échec
    await after(60, down={"text": "<html>Maintenance</html>"})
    assert hass.states.get(MAIN).state == "on" and warnings() == 0
    await after(61, down={"exc": TimeoutError()})
    assert aioclient_mock.call_count == 2  # panne de réseau : un second essai
    assert hass.states.get(MAIN).state == "unavailable" and warnings() == 1
    await after(61)
    assert hass.states.get(MAIN).state == "on" and hass.states.get(ERROR).state == "off"
    assert announced() == []


async def test_restart_keeps_memory(hass, run, site, entry):
    start, after, announced = run
    site.items = [Item(1)]
    await start()
    await hass.config_entries.async_unload(entry.entry_id)
    site.items = [Item(2)]
    await start()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sorted(announced()) == [("new_incident", 2), ("resolved_incident", 1)]


async def test_refresh_button(hass, run, freezer):
    start, _, _ = run
    await start()

    async def press():
        target = {"entity_id": "button.swde_4960_refresh"}
        await hass.services.async_call("button", "press", target, blocking=True)

    with pytest.raises(HomeAssistantError):
        await press()
    freezer.tick(timedelta(minutes=6))
    await press()
    assert hass.states.get("sensor.swde_4960_last_check").state == "2026-12-23T12:06:00+00:00"


async def test_down_at_startup(hass, entry, aioclient_mock):
    aioclient_mock.get("https://www.swde.be/fr/works?text=4960", status=500)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_config_flow(hass, site, aioclient_mock):
    site.serve(aioclient_mock)
    flow = await hass.config_entries.flow.async_init("swde", context={"source": config_entries.SOURCE_USER})

    async def answer(flow, postcode):
        return await hass.config_entries.flow.async_configure(flow["flow_id"], {"postcode": postcode})

    assert (await answer(flow, "abc"))["errors"] == {"postcode": "invalid_postcode"}
    aioclient_mock.clear_requests()
    aioclient_mock.get("https://www.swde.be/fr/works?text=4960", exc=TimeoutError())
    assert (await answer(flow, "4960"))["errors"] == {"base": "cannot_connect"}
    site.serve(aioclient_mock)
    result = await answer(flow, " 4960 ")
    assert result["type"] == "create_entry" and result["title"] == "SWDE 4960"
    await hass.async_block_till_done()

    flow = await hass.config_entries.flow.async_init("swde", context={"source": config_entries.SOURCE_USER})
    assert (await answer(flow, "4960"))["reason"] == "already_configured"

    entry = result["result"]
    options = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(options["flow_id"], {"interval": 30})
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval == timedelta(minutes=30)
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_blueprint(hass, run, site, entry):
    file = Path(__file__).parents[1] / "blueprints/automation/swde/alerte_incident.yaml"
    blueprint = models.Blueprint(yaml_util.load_yaml_dict(str(file)), expected_domain="automation", schema=dict)
    message = "{{ titre }}|{{ perturbation }}|{{ debut }}|{{ fin }}|{{ lieu }}|{{ rues }}"
    inputs = {
        "evenement": EVENT,
        "actions_debut": [{"event": "debut", "event_data": {"message": message}}],
        "actions_fin": [{"event": "fin", "event_data": {"message": "{{ titre }}"}}],
    }
    config = models.BlueprintInputs(blueprint, {"use_blueprint": {"path": "x", "input": inputs}}).async_substitute()
    await hass.config.async_set_time_zone("Europe/Brussels")
    assert await async_setup_component(hass, "automation", {"automation": {"id": "x", "alias": "x", **config}})
    begin, end = async_capture_events(hass, "debut"), async_capture_events(hass, "fin")
    start, after, _ = run
    await start()
    site.items = [Item(1), Item(2)]
    await after()
    assert len(begin) == 2 and not end
    assert begin[0].data["message"].split("|")[1:] == [
        "Coupure d’eau, Baisse de pression",
        "23/12 à 08:23",
        "23/12 à 16:30",
        "Malmedy",
        "de la Mainry, Rue Haute, Rue Basse",
    ]
    site.items = []
    await after()
    assert len(begin) == 2 and len(end) == 2

    # Un incident apparu pendant un redémarrage est annoncé, l'ancien événement ne l'est pas de nouveau.
    await hass.config_entries.async_unload(entry.entry_id)
    await start()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(begin) == 2 and len(end) == 2
    await hass.config_entries.async_unload(entry.entry_id)
    site.items = [Item(3)]
    await start()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(begin) == 3 and len(end) == 2
