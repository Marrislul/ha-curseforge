"""Tests for telling links, IDs and names apart."""

import pytest

from custom_components.curseforge_downloads.api import (
    InvalidTargetError,
    Kind,
    Target,
    parse_target,
)


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        (" 13592 ", Kind.PROJECT, "13592"),
        ("https://www.curseforge.com/wow/addons/masque", Kind.PROJECT, "wow/addons/masque"),
        ("https://www.curseforge.com/wow/addons/masque/files/all?page=1", Kind.PROJECT, "wow/addons/masque"),
        ("www.curseforge.com/minecraft/mc-mods/jei/", Kind.PROJECT, "minecraft/mc-mods/jei"),
        ("https://www.curseforge.com/projects/13592", Kind.PROJECT, "13592"),
        ("https://www.curseforge.com/members/Some%20body/projects", Kind.AUTHOR, "Some body"),
        ("Somebody", Kind.AUTHOR, "Somebody"),
    ],
)
def test_valid(text, kind, value):
    """Every supported input is recognized."""
    assert parse_target(text) == Target(kind, value)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "  ",
        "https://www.curseforge.com/wow",
        "https://www.curseforge.com/",
        "https://example.com/wow/addons/masque",
        "https://notcurseforge.com/wow/addons/masque",
        "https://[broken/wow/addons/masque",
    ],
)
def test_invalid(text):
    """Other links and empty input are refused."""
    with pytest.raises(InvalidTargetError):
        parse_target(text)
