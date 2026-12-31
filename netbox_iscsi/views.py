from django.db.models import Count, Sum
from django.utils.translation import gettext_lazy as _

from dcim.models import Device
from extras.ui.panels import CustomFieldsPanel, TagsPanel
from netbox.ui import attrs, layout, panels
from netbox.views import generic
from utilities.query import count_related
from utilities.views import ViewTab, register_model_view
from virtualization.models import VirtualDisk, VirtualMachine

from . import filtersets, forms, tables
from .models import LUN, Datastore, Initiator, Portal, Target
from .topology import get_checks, get_impact, get_paths, path_switches, related_luns, serialize

PATH_PERMISSIONS = ('dcim.view_interface', 'dcim.view_device', 'ipam.view_ipaddress')


#
# Panels
#

class TargetPanel(panels.ObjectAttributesPanel):
    name = attrs.TextAttr('name')
    iqn = attrs.TextAttr('iqn', label='IQN', copy_button=True)
    host = attrs.RelatedObjectAttr('host', linkify=True, label=_('Host'))
    description = attrs.TextAttr('description')


class PortalPanel(panels.ObjectAttributesPanel):
    target = attrs.RelatedObjectAttr('target', linkify=True)
    ip_address = attrs.RelatedObjectAttr('ip_address', linkify=True, label=_('IP address'))
    interface = attrs.RelatedObjectAttr('ip_address.assigned_object', linkify=True, label=_('Interface'))
    port = attrs.TextAttr('port')
    description = attrs.TextAttr('description')


class LUNPanel(panels.ObjectAttributesPanel):
    target = attrs.RelatedObjectAttr('target', linkify=True)
    iqn = attrs.TextAttr('target.iqn', label='IQN', copy_button=True)
    host = attrs.RelatedObjectAttr('target.host', linkify=True, label=_('Host'))
    number = attrs.TextAttr('number', label=_('Number'))
    size = attrs.TemplatedAttr('size', template_name='netbox_iscsi/size.html')
    wwid = attrs.TextAttr('wwid', label='WWID', copy_button=True)
    description = attrs.TextAttr('description')


class InitiatorPanel(panels.ObjectAttributesPanel):
    iqn = attrs.TextAttr('iqn', label='IQN', copy_button=True)
    host = attrs.RelatedObjectAttr('host', linkify=True, label=_('Host'))
    description = attrs.TextAttr('description')


class DatastorePanel(panels.ObjectAttributesPanel):
    type = attrs.ChoiceAttr('type')
    cluster = attrs.RelatedObjectAttr('cluster', linkify=True)
    lun = attrs.RelatedObjectAttr('lun', linkify=True, label='LUN')
    proxmox_storage = attrs.TextAttr('proxmox_storage')
    description = attrs.TextAttr('description')


def disks_context(request, disks):
    disks = disks.restrict(request.user, 'view').select_related('virtual_machine').order_by('virtual_machine', 'name')
    table = tables.DiskTable(disks)
    table.configure(request)
    return {'table': table, 'disk_total': disks.aggregate(total=Sum('size'))['total'] or 0}


#
# Views shared by every model
#

def register_views(model, queryset, filterset, table, filter_form, form, import_form, bulk_edit_form):
    """
    Attach the list, edit, delete and bulk views; the detail views are declared below.
    """
    def view(name, base, detail=False, path=None, **attributes):
        cls = type(f'{model.__name__}{name.title().replace("_", "")}View', (base,), attributes)
        register_model_view(model, name, path=path, detail=detail)(cls)

    plain = model.objects.all()
    bulk = {'queryset': queryset, 'filterset': filterset, 'table': table}
    view('list', generic.ObjectListView, path='', filterset_form=filter_form, **bulk)
    view('add', generic.ObjectEditView, queryset=plain, form=form)
    view('edit', generic.ObjectEditView, detail=True, queryset=plain, form=form)
    view('delete', generic.ObjectDeleteView, detail=True, queryset=plain)
    view('bulk_import', generic.BulkImportView, path='import', queryset=plain, model_form=import_form)
    view('bulk_edit', generic.BulkEditView, path='edit', form=bulk_edit_form, **bulk)
    view('bulk_delete', generic.BulkDeleteView, path='delete', **bulk)


register_views(
    Target,
    Target.objects.annotate(portal_count=count_related(Portal, 'target'), lun_count=count_related(LUN, 'target')),
    filtersets.TargetFilterSet, tables.TargetTable, forms.TargetFilterForm, forms.TargetForm,
    forms.TargetImportForm, forms.TargetBulkEditForm,
)
register_views(
    Portal, Portal.objects.all(),
    filtersets.PortalFilterSet, tables.PortalTable, forms.PortalFilterForm, forms.PortalForm,
    forms.PortalImportForm, forms.PortalBulkEditForm,
)
register_views(
    LUN,
    LUN.objects.annotate(
        initiator_count=Count('initiators', distinct=True), datastore_count=Count('datastores', distinct=True),
    ),
    filtersets.LUNFilterSet, tables.LUNTable, forms.LUNFilterForm, forms.LUNForm,
    forms.LUNImportForm, forms.LUNBulkEditForm,
)
register_views(
    Initiator, Initiator.objects.all(),
    filtersets.InitiatorFilterSet, tables.InitiatorTable, forms.InitiatorFilterForm, forms.InitiatorForm,
    forms.InitiatorImportForm, forms.InitiatorBulkEditForm,
)
register_views(
    Datastore, Datastore.objects.annotate(disk_count=Count('virtual_disks', distinct=True)),
    filtersets.DatastoreFilterSet, tables.DatastoreTable, forms.DatastoreFilterForm, forms.DatastoreForm,
    forms.DatastoreImportForm, forms.DatastoreBulkEditForm,
)


#
# Detail views
#

def related(model, param):
    return panels.ObjectsTablePanel(
        f'netbox_iscsi.{model}', filters={param: lambda ctx: ctx['object'].pk},
    )


COMMON_PANELS = (CustomFieldsPanel(), TagsPanel(), panels.CommentsPanel())


@register_model_view(Target)
class TargetView(generic.ObjectView):
    template_name = 'generic/object.html'
    queryset = Target.objects.all()
    layout = layout.SimpleLayout(
        left_panels=[TargetPanel()],
        right_panels=[*COMMON_PANELS],
        bottom_panels=[related('LUN', 'target_id'), related('Portal', 'target_id')],
    )


@register_model_view(Portal)
class PortalView(generic.ObjectView):
    template_name = 'generic/object.html'
    queryset = Portal.objects.all()
    layout = layout.SimpleLayout(left_panels=[PortalPanel()], right_panels=[*COMMON_PANELS])


@register_model_view(LUN)
class LUNView(generic.ObjectView):
    template_name = 'generic/object.html'
    queryset = LUN.objects.all()
    layout = layout.Layout(
        layout.Row(layout.Column(panels.TemplatePanel('netbox_iscsi/paths.html'))),
        layout.Row(
            layout.Column(
                LUNPanel(), panels.TemplatePanel('netbox_iscsi/checks.html'), *COMMON_PANELS,
                panels.PluginContentPanel('left_page'),
            ),
            layout.Column(
                panels.TemplatePanel('netbox_iscsi/disks.html'), related('Datastore', 'lun_id'),
                panels.PluginContentPanel('right_page'),
            ),
        ),
        layout.Row(layout.Column(panels.PluginContentPanel('full_width_page'))),
    )

    def get_extra_context(self, request, instance):
        disks = VirtualDisk.objects.filter(iscsi_datastores__lun=instance)
        context = disks_context(request, disks)
        if request.user.has_perms(PATH_PERMISSIONS):
            hosts = get_paths(instance, request.user)
            machines = disks.values('virtual_machine').distinct().count()
            context['paths'] = serialize(instance, hosts, machines)
            context['checks'] = get_checks(instance, hosts)
        return context


@register_model_view(Initiator)
class InitiatorView(generic.ObjectView):
    template_name = 'generic/object.html'
    queryset = Initiator.objects.all()
    layout = layout.SimpleLayout(
        left_panels=[InitiatorPanel()],
        right_panels=[*COMMON_PANELS],
        bottom_panels=[related('LUN', 'initiator_id')],
    )


@register_model_view(Datastore)
class DatastoreView(generic.ObjectView):
    template_name = 'generic/object.html'
    queryset = Datastore.objects.all()
    layout = layout.SimpleLayout(
        left_panels=[DatastorePanel(), *COMMON_PANELS],
        right_panels=[panels.TemplatePanel('netbox_iscsi/disks.html')],
    )

    def get_extra_context(self, request, instance):
        return disks_context(request, instance.virtual_disks.all())


#
# "Storage" tab of a virtual machine
#

def machine_datastores(machine):
    return Datastore.objects.filter(virtual_disks__virtual_machine=machine).distinct()


@register_model_view(VirtualMachine, 'iscsi_storage', path='storage')
class VirtualMachineStorageView(generic.ObjectView):
    queryset = VirtualMachine.objects.all()
    template_name = 'netbox_iscsi/virtualmachine_storage.html'
    tab = ViewTab(
        label=_('Storage'),
        badge=lambda obj: machine_datastores(obj).count(),
        permission='netbox_iscsi.view_datastore',
        weight=550,
        hide_if_empty=True,
    )

    def get_extra_context(self, request, instance):
        stores = machine_datastores(instance).restrict(request.user, 'view').select_related('lun__target')
        show_paths = request.user.has_perms(PATH_PERMISSIONS)
        chains = []
        for store in stores:
            hosts = []
            if store.lun and show_paths:
                for host in get_paths(store.lun, request.user):
                    hosts.append({
                        'initiator': host['initiator'],
                        'count': len(host['paths']),
                        'nics': sorted({n.name for p in host['paths'] for n in p['nics']}),
                        'switches': sorted({s.name for p in host['paths'] for s in path_switches(p)}),
                    })
            disks = store.virtual_disks.filter(virtual_machine=instance)
            chains.append({
                'datastore': store, 'disks': disks, 'hosts': hosts,
                'size': disks.aggregate(total=Sum('size'))['total'],
                'portals': store.lun.target.portals.count() if store.lun else 0,
            })
        visible = {chain['datastore'].pk: chain['datastore'] for chain in chains}
        disks = []
        for disk in instance.virtualdisks.restrict(request.user, 'view').order_by('name'):
            linked = [store.pk for store in disk.iscsi_datastores.all()]
            # The Proxmox storage is only known when the Proxbox plugin is installed and has synchronized this disk
            state = getattr(disk, 'proxbox_sync_state', None)
            disks.append({
                'disk': disk, 'datastore': visible.get(linked[0]) if linked else None, 'linked': bool(linked),
                'proxmox_storage': getattr(getattr(state, 'proxbox_storage', None), 'name', None),
            })
        return {'chains': chains, 'disks': disks, 'proxmox': any(d['proxmox_storage'] for d in disks)}


#
# "iSCSI impact" tab of a device
#

@register_model_view(Device, 'iscsi_impact', path='iscsi-impact')
class DeviceImpactView(generic.ObjectView):
    queryset = Device.objects.all()
    template_name = 'netbox_iscsi/device_impact.html'
    additional_permissions = ['netbox_iscsi.view_lun', *PATH_PERMISSIONS]
    tab = ViewTab(
        label=_('iSCSI impact'),
        visible=lambda obj: related_luns(obj).exists(),
        permission='netbox_iscsi.view_lun',
        weight=2500,
    )

    def get_extra_context(self, request, instance):
        impact = get_impact(instance, request.user)
        return {
            'impact': impact,
            'lost_machines': len({m.pk for i in impact if i['status'] == 'lost' for m in i['machines']}),
            'cut_hosts': len({h['initiator'].pk for i in impact for h in i['hosts'] if h['left'] == 0}),
            'unknown': any(h['left'] is None for i in impact for h in i['hosts'])
            or any(i['status'] == 'unknown' for i in impact),
            'degraded': any(i['status'] == 'degraded' for i in impact),
        }
