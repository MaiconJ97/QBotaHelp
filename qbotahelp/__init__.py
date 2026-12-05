def classFactory(iface):
    """Create the plugin instance for the interface supplied by QGIS."""
    from .plugin import QBotaHelpPlugin

    return QBotaHelpPlugin(iface)
