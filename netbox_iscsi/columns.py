"""Columns added to the virtual disk tables of NetBox: the datastore and the LUN behind each disk."""
import django_tables2 as tables
from django.apps import apps
from django.utils.translation import gettext_lazy as _

from utilities.tables import register_table_column
from virtualization.tables import VirtualDiskTable, VirtualMachineVirtualDiskTable

DATASTORE = """
{% for datastore in record.iscsi_datastores.all %}
  <a href="{{ datastore.get_absolute_url }}">{{ datastore.name }}</a>
{% empty %}&mdash;{% endfor %}
"""

LUN = """
{% for datastore in record.iscsi_datastores.all %}
  {% if datastore.lun %}<a href="{{ datastore.lun.get_absolute_url }}">{{ datastore.lun.name }}</a>{% else %}&mdash;{% endif %}
{% empty %}&mdash;{% endfor %}
"""

# Read from what Proxbox recorded: it also names the local storages, which have no datastore
PROXMOX_STORAGE = "{{ record.proxbox_sync_state.proxbox_storage.name|default:'—' }}"


def register():
    added = [('iscsi_datastore', _('Datastore'), DATASTORE), ('iscsi_lun', 'LUN', LUN)]
    if apps.is_installed('netbox_proxbox'):
        added.append(('iscsi_proxmox_storage', _('Proxmox storage'), PROXMOX_STORAGE))
    for name, label, template in added:
        column = tables.TemplateColumn(template_code=template, verbose_name=label, orderable=False)
        register_table_column(column, name, VirtualDiskTable, VirtualMachineVirtualDiskTable)
