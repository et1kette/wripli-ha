"""Tests for Home Assistant 2026.8 config-entry-scoped device ownership."""

from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.wripli.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

MAC = "AABBCCDDEEFF"


async def test_entry_owns_its_own_device(init_integration: MockConfigEntry, hass: HomeAssistant) -> None:
    """A loaded entry registers one device per system on the account, owned by that entry."""
    assert init_integration.state is ConfigEntryState.LOADED

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), init_integration.entry_id)

    assert len(devices) == 1
    assert devices[0].config_entry_id == init_integration.entry_id


async def test_two_entries_get_separate_devices(
    hass: HomeAssistant,
    mock_api: AiohttpClientMocker,
    init_integration: MockConfigEntry,
) -> None:
    """Two accounts that see the same system never share a device, and entry-scoped lookups keep them apart."""
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        title="second@example.com",
        data={CONF_EMAIL: "second@example.com", CONF_PASSWORD: "secret"},
    )
    second_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(second_entry.entry_id)
    await hass.async_block_till_done()

    device_registry = dr.async_get(hass)
    identifier = (DOMAIN, dr.format_mac(MAC))
    first_device = device_registry.async_get_device_by_identifier(identifier, init_integration.entry_id)
    second_device = device_registry.async_get_device_by_identifier(identifier, second_entry.entry_id)

    assert first_device is not None
    assert second_device is not None
    assert first_device.id != second_device.id
