"""Tests for the setup dialogs."""

import aiohttp
import pytest

from custom_components.curseforge_downloads.const import DOMAIN

from .conftest import project_json


async def submit(hass, target):
    """Open the dialog and send the input."""
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert flow["type"] == "form"
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {"target": target})
    await hass.async_block_till_done()
    return result


async def test_project_by_link(hass, cfwidget):
    """A link creates an entry with the ID behind it."""
    cfwidget.set("wow/addons/alpha", project_json(1, "Alpha", 100))
    result = await submit(hass, "https://www.curseforge.com/wow/addons/alpha")
    assert result["type"] == "create_entry"
    assert result["title"] == "Alpha"
    assert result["data"] == {"kind": "project", "id": 1}
    assert hass.states.get("sensor.alpha_downloads").state == "100"

    # The same project by ID is the same entry.
    result = await submit(hass, "1")
    assert result["reason"] == "already_configured"


async def test_author_by_name(hass, cfwidget):
    """A name creates an entry for all projects."""
    cfwidget.set_author(1, 2, path="author/search/Somebody")
    result = await submit(hass, "Somebody")
    assert result["type"] == "create_entry"
    assert result["data"] == {"kind": "author", "id": 7}
    assert hass.states.get("sensor.somebody_total_downloads").state == "120"


@pytest.mark.parametrize(
    ("target", "path", "answer", "text", "field", "error"),
    [
        ("https://example.com/a/b/c", "x", 404, "", "target", "invalid_target"),
        ("9", "9", 404, "", "target", "project_not_found"),
        ("Nobody", "author/search/Nobody", 500, '{"error":"record not found"}', "target", "author_not_found"),
        ("9", "9", 500, "oops", "base", "cannot_connect"),
        ("9", "9", 200, "<html>", "base", "cannot_connect"),
        ("9", "9", {"id": 9}, "", "base", "cannot_connect"),
        ("9", "9", aiohttp.ClientError(), "", "base", "cannot_connect"),
        ("9", "9", TimeoutError(), "", "base", "cannot_connect"),
    ],
)
async def test_errors(hass, cfwidget, target, path, answer, text, field, error):
    """Errors are shown in the form, which can be sent again."""
    cfwidget.set(path, answer, text)
    result = await submit(hass, target)
    assert result["type"] == "form"
    assert result["errors"] == {field: error}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"target": "1"})
    assert result["type"] == "create_entry"


async def test_options_add_project(hass, cfwidget, author_entry):
    """A project that cfwidget does not list can be added by link."""
    cfwidget.set_author(1)
    cfwidget.set("wow/addons/beta", project_json(2, "Beta", 20))
    await hass.config_entries.async_setup(author_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.somebody_total_downloads").state == "100"

    flow = await hass.config_entries.options.async_init(author_entry.entry_id)
    for wrong, error in (("Somebody", "invalid_project"), ("404", "project_not_found")):
        cfwidget.set("404", 404)
        flow = await hass.config_entries.options.async_configure(
            flow["flow_id"], {"extra_projects": [wrong]}
        )
        assert flow["errors"] == {"extra_projects": error}
        assert flow["description_placeholders"] == {"project": wrong}

    result = await hass.config_entries.options.async_configure(
        flow["flow_id"],
        {"extra_projects": ["https://www.curseforge.com/wow/addons/beta", "2"]},
    )
    await hass.async_block_till_done()
    assert result["data"] == {"extra_projects": [2]}
    assert hass.states.get("sensor.somebody_total_downloads").state == "120"

    # An added project that was deleted on CurseForge does not block the form.
    cfwidget.set("2", 404)
    flow = await hass.config_entries.options.async_init(author_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"extra_projects": ["2"]}
    )
    assert result["type"] == "create_entry"


async def test_no_options_for_single_project(hass, cfwidget):
    """There is nothing to set for a single project."""
    result = await submit(hass, "1")
    assert not result["result"].supports_options
