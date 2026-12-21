"""Tests for the search button."""

import asyncio

import aiohttp
import pytest

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_get_persistent_notifications,
)

from custom_components.curseforge_downloads.api import CurseForgeClient
from custom_components.curseforge_downloads.const import (
    CONF_ID,
    CONF_KIND,
    DOMAIN,
    UPDATE_INTERVAL,
)

from .conftest import SEARCH, project_json

BUTTON = "button.somebody_search_for_new_projects"
GAMMA = "sensor.somebody_gamma_downloads"
TOTAL = "sensor.somebody_total_downloads"


@pytest.fixture
async def entry(hass, cfwidget, author_entry):
    """The author entry, set up, with a third project that is not tracked."""
    cfwidget.set("3", project_json(3, "Gamma", 5))
    cfwidget.set_search(1, 2, 3)
    await hass.config_entries.async_setup(author_entry.entry_id)
    await hass.async_block_till_done()
    return author_entry


async def press(hass, entity=BUTTON):
    """Press the button."""
    await hass.services.async_call("button", "press", {"entity_id": entity}, blocking=True)
    await hass.async_block_till_done()


def value(hass, entity):
    """Return a state, None if the entity does not exist."""
    state = hass.states.get(entity)
    return state and state.state


def message(hass):
    """Return the text of the only notification."""
    (notification,) = async_get_persistent_notifications(hass).values()
    return notification["message"]


async def test_no_search_without_press(hass, cfwidget, entry):
    """Only the button searches."""
    assert cfwidget.count(SEARCH) == 0
    assert value(hass, GAMMA) is None
    assert value(hass, TOTAL) == "120"


async def test_press(hass, cfwidget, entry, freezer):
    """A missing project is added and stays."""
    await press(hass)
    assert value(hass, GAMMA) == "5"
    assert value(hass, TOTAL) == "125"
    assert message(hass) == "New projects found:\n\n- Gamma\n\nTracked projects: 3"
    assert entry.options == {"extra_projects": [3]}

    await press(hass)
    assert message(hass) == "No new projects found. Tracked projects: 3"

    # cfwidget does not list it yet.
    freezer.tick(UPDATE_INTERVAL)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert value(hass, TOTAL) == "125"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert value(hass, TOTAL) == "125"


async def test_press_during_update(hass, cfwidget, entry, monkeypatch):
    """An update that ends after the search does not drop the new project."""
    get_project = CurseForgeClient.async_get_project

    async def slow_for_alpha(self, project):
        if project == 1:
            await asyncio.sleep(0.2)
        return await get_project(self, project)

    monkeypatch.setattr(CurseForgeClient, "async_get_project", slow_for_alpha)
    await asyncio.gather(entry.runtime_data.async_refresh(), press(hass))
    # Not the states: they would not show the loss before the next update.
    assert entry.runtime_data.data.total == 125


async def test_several_pages(hass, cfwidget, entry):
    """All pages of the search are read."""
    cfwidget.set_search(1, 2, total=3)
    cfwidget.set_search(3, index=2, total=3)
    await press(hass)
    assert value(hass, TOTAL) == "125"


async def test_german(hass, cfwidget, entry):
    """The notification is translated."""
    hass.config.language = "de"
    await press(hass)
    assert message(hass) == "Neue Projekte gefunden:\n\n- Gamma\n\nVerfolgte Projekte: 3"


@pytest.mark.parametrize("answer", [503, 404, TimeoutError(), aiohttp.ClientError(), {}, []])
@pytest.mark.parametrize("path", ["games", "mods/search?gameId=1&authorId=7&index=0"])
async def test_search_fails(hass, cfwidget, entry, path, answer):
    """The user sees an error, and nothing changes."""
    cfwidget.set(f"{SEARCH}/{path}", answer)
    with pytest.raises(HomeAssistantError, match="The search did not work completely"):
        await press(hass)
    assert value(hass, TOTAL) == "120"


async def test_one_found_project_fails(hass, cfwidget, entry):
    """What can be loaded is added, and the user is told that something is missing."""
    cfwidget.set("4", 503)
    cfwidget.set_search(1, 2, 3, 4)
    with pytest.raises(HomeAssistantError, match="could not be loaded: 4"):
        await press(hass)
    assert value(hass, TOTAL) == "125"

    cfwidget.set("4", project_json(4, "Delta", 1))
    await press(hass)
    assert value(hass, TOTAL) == "126"


async def test_no_button_for_single_project(hass, cfwidget):
    """A single project has no author to search for."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Alpha",
        unique_id="project_1",
        data={CONF_KIND: "project", CONF_ID: 1},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.alpha_downloads").state == "100"
    assert not hass.states.async_all("button")
