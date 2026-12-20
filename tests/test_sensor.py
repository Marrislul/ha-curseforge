"""Tests for the sensors and the hourly update."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.curseforge_downloads.const import UPDATE_INTERVAL

from .conftest import project_json

ALPHA = "sensor.somebody_alpha_downloads"
BETA = "sensor.somebody_beta_downloads"
TOTAL = "sensor.somebody_total_downloads"


async def setup(hass, entry):
    """Set up the entry."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def update(hass, freezer):
    """Let the next hourly update happen."""
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


def states(hass):
    """Return the three states."""
    return [hass.states.get(entity).state for entity in (ALPHA, BETA, TOTAL)]


async def test_states(hass, cfwidget, author_entry):
    """Each project has a sensor, plus one for the sum."""
    await setup(hass, author_entry)
    assert states(hass) == ["100", "20", "120"]
    attributes = hass.states.get(ALPHA).attributes
    assert attributes["state_class"] == "total"
    assert attributes["url"] == "https://www.curseforge.com/wow/addons/alpha"
    assert attributes["entity_picture"] == "https://media.forgecdn.net/1.png"

    assert await hass.config_entries.async_unload(author_entry.entry_id)


async def test_new_numbers_and_new_project(hass, cfwidget, author_entry, freezer):
    """Updates change the numbers and add sensors for new projects."""
    await setup(hass, author_entry)
    cfwidget.set("1", project_json(1, "Alpha", 150))
    cfwidget.set("3", project_json(3, "Gamma", 5))
    cfwidget.set_author(1, 2, 3)
    await update(hass, freezer)
    assert states(hass) == ["150", "20", "175"]
    assert hass.states.get("sensor.somebody_gamma_downloads").state == "5"


async def test_failed_project_keeps_number(hass, cfwidget, author_entry, freezer):
    """One failed request does not make the sum drop."""
    await setup(hass, author_entry)
    cfwidget.set("1", project_json(1, "Alpha", 150))
    cfwidget.set("2", 502)
    await update(hass, freezer)
    assert states(hass) == ["150", "20", "170"]


async def test_failed_project_at_start(hass, cfwidget, author_entry, freezer):
    """Without an earlier number, the sum is unknown instead of too low."""
    cfwidget.set("2", 502)
    await setup(hass, author_entry)
    assert hass.states.get(ALPHA).state == "100"
    assert hass.states.get(BETA) is None
    assert hass.states.get(TOTAL).state == "unknown"

    cfwidget.set("2", project_json(2, "Beta", 20))
    await update(hass, freezer)
    assert states(hass) == ["100", "20", "120"]


async def test_deleted_project(hass, cfwidget, author_entry, freezer):
    """A deleted project leaves the sum."""
    await setup(hass, author_entry)
    cfwidget.set("2", 404)
    await update(hass, freezer)
    assert states(hass) == ["100", "unavailable", "100"]


async def test_cfwidget_down(hass, cfwidget, author_entry, freezer):
    """Sensors are unavailable while nothing can be loaded, then recover."""
    await setup(hass, author_entry)
    cfwidget.set("author/7", 503)
    await update(hass, freezer)
    assert states(hass) == ["unavailable"] * 3

    cfwidget.set_author(1, 2)
    await update(hass, freezer)
    assert states(hass) == ["100", "20", "120"]

    cfwidget.set("1", 503)
    cfwidget.set("2", 503)
    await update(hass, freezer)
    assert states(hass) == ["unavailable"] * 3


async def test_retry_at_start(hass, cfwidget, author_entry):
    """Home Assistant tries again later if cfwidget is down at the start."""
    cfwidget.set("author/7", 503)
    await setup(hass, author_entry)
    assert author_entry.state is ConfigEntryState.SETUP_RETRY


async def test_german_names(hass, cfwidget, author_entry):
    """The sensor names are translated."""
    hass.config.language = "de"
    await setup(hass, author_entry)
    names = {state.attributes["friendly_name"] for state in hass.states.async_all("sensor")}
    assert names == {"Somebody Alpha Downloads", "Somebody Beta Downloads", "Somebody Downloads gesamt"}
