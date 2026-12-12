"""Built-in download-manager integrations.

Plugins are imported by :class:`gamedock.downloaders.registry.DownloaderRegistry`.
Add a new module with a ``PLUGIN`` instance to expose another manager.
"""

from .base import DownloaderField, DownloaderPlugin, DownloaderStatus

__all__ = ["DownloaderField", "DownloaderPlugin", "DownloaderStatus"]
