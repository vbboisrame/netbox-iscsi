from django.utils.translation import gettext_lazy as _

from netbox.plugins import PluginMenu, PluginMenuButton, PluginMenuItem


def item(model, label):
    def button(action, title, icon):
        return PluginMenuButton(
            link=f'plugins:netbox_iscsi:{model}_{action}', title=title, icon_class=f'mdi mdi-{icon}',
            permissions=[f'netbox_iscsi.add_{model}'],
        )

    return PluginMenuItem(
        link=f'plugins:netbox_iscsi:{model}_list',
        link_text=label,
        permissions=[f'netbox_iscsi.view_{model}'],
        buttons=(button('add', _('Add'), 'plus-thick'), button('bulk_import', _('Import'), 'upload')),
    )


menu = PluginMenu(
    label=_('iSCSI storage'),
    icon_class='mdi mdi-database',
    groups=(
        (_('Storage'), (item('lun', 'LUNs'), item('datastore', _('Datastores')))),
        (_('Network'), (
            item('target', _('Targets')), item('portal', _('Portals')), item('initiator', _('Initiators')),
        )),
    ),
)
