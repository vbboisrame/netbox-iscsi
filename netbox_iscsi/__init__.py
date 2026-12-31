from netbox.plugins import PluginConfig

__version__ = '0.2.0'


class ISCSIConfig(PluginConfig):
    name = 'netbox_iscsi'
    verbose_name = 'iSCSI storage'
    description = 'Document iSCSI multipath (MPIO) storage'
    version = __version__
    base_url = 'iscsi'
    min_version = '4.7.0'


config = ISCSIConfig
