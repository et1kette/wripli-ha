"""
Entity package for wripli.

Architecture:
    All platform entities inherit from (PlatformEntity, WripliEntity).
    Entities read their device from coordinator.data and never call the API client directly.
    Each device of the account gets its own Home Assistant device, identified by its MAC address.
    Unique IDs follow the pattern: {mac}_{description.key}

See entity/base.py for the WripliEntity base class.
"""

from .base import WripliEntity

__all__ = ["WripliEntity"]
