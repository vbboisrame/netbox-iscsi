import django_tables2 as tables
from django.utils.translation import gettext_lazy as _

from netbox.tables import PrimaryModelTable, columns
from utilities.templatetags.helpers import humanize_disk_capacity
from virtualization.tables import VirtualDiskTable

from .models import LUN, Datastore, Initiator, Portal, Target

COMMON = ('description', 'owner', 'comments', 'tags', 'created', 'last_updated')


def count(viewname, param, label):
    return columns.LinkedCountColumn(
        viewname=f'plugins:netbox_iscsi:{viewname}_list', url_params={param: 'pk'}, verbose_name=label,
    )


class HostTable(PrimaryModelTable):
    host = tables.Column(verbose_name=_('Host'), linkify=True, orderable=False)


class TargetTable(HostTable):
    name = tables.Column(verbose_name=_('Name'), linkify=True)
    portal_count = count('portal', 'target_id', _('Portals'))
    lun_count = count('lun', 'target_id', 'LUNs')
    tags = columns.TagColumn(url_name='plugins:netbox_iscsi:target_list')

    class Meta(PrimaryModelTable.Meta):
        model = Target
        fields = ('pk', 'id', 'name', 'iqn', 'host', 'portal_count', 'lun_count', *COMMON)
        default_columns = ('pk', 'name', 'iqn', 'host', 'portal_count', 'lun_count')


class PortalTable(PrimaryModelTable):
    portal = tables.Column(
        verbose_name=_('Portal'), accessor='pk', linkify=lambda record: record.get_absolute_url(),
        order_by=('ip_address', 'port'),
    )
    target = tables.Column(verbose_name=_('Target'), linkify=True)
    ip_address = tables.Column(verbose_name=_('IP address'), linkify=True)
    interface = tables.Column(
        verbose_name=_('Interface'), accessor='ip_address__assigned_object', linkify=True, orderable=False,
    )
    tags = columns.TagColumn(url_name='plugins:netbox_iscsi:portal_list')

    class Meta(PrimaryModelTable.Meta):
        model = Portal
        fields = ('pk', 'id', 'portal', 'target', 'ip_address', 'interface', 'port', *COMMON)
        default_columns = ('pk', 'portal', 'target', 'interface')

    def render_portal(self, record):
        return str(record)


class LUNTable(PrimaryModelTable):
    name = tables.Column(verbose_name=_('Name'), linkify=True)
    target = tables.Column(verbose_name=_('Target'), linkify=True)
    initiator_count = count('initiator', 'lun_id', _('Initiators'))
    datastore_count = count('datastore', 'lun_id', _('Datastores'))
    tags = columns.TagColumn(url_name='plugins:netbox_iscsi:lun_list')

    class Meta(PrimaryModelTable.Meta):
        model = LUN
        fields = (
            'pk', 'id', 'name', 'target', 'number', 'size', 'wwid', 'initiator_count', 'datastore_count', *COMMON,
        )
        default_columns = ('pk', 'name', 'target', 'number', 'size', 'initiator_count', 'datastore_count')

    def render_size(self, value):
        return humanize_disk_capacity(value)


class InitiatorTable(HostTable):
    iqn = tables.Column(verbose_name='IQN', linkify=True)
    luns = columns.ManyToManyColumn(verbose_name='LUNs', linkify_item=True)
    tags = columns.TagColumn(url_name='plugins:netbox_iscsi:initiator_list')

    class Meta(PrimaryModelTable.Meta):
        model = Initiator
        fields = ('pk', 'id', 'iqn', 'host', 'luns', *COMMON)
        default_columns = ('pk', 'iqn', 'host', 'luns')


class DatastoreTable(PrimaryModelTable):
    name = tables.Column(verbose_name=_('Name'), linkify=True)
    type = columns.ChoiceFieldColumn(verbose_name=_('Type'))
    cluster = tables.Column(verbose_name=_('Cluster'), linkify=True)
    lun = tables.Column(verbose_name='LUN', linkify=True)
    disk_count = tables.Column(verbose_name=_('Virtual disks'))
    tags = columns.TagColumn(url_name='plugins:netbox_iscsi:datastore_list')

    class Meta(PrimaryModelTable.Meta):
        model = Datastore
        fields = ('pk', 'id', 'name', 'type', 'cluster', 'lun', 'disk_count', 'proxmox_storage', *COMMON)
        default_columns = ('pk', 'name', 'type', 'cluster', 'lun', 'disk_count')


class DiskTable(VirtualDiskTable):
    """
    Virtual disks as shown inside a panel: read-only, without selection or row actions.
    """
    pk = None
    actions = None

    class Meta(VirtualDiskTable.Meta):
        fields = ('virtual_machine', 'name', 'size')
        default_columns = ('virtual_machine', 'name', 'size')
        orderable = False
