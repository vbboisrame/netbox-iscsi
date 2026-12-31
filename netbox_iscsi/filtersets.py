import django_filters
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from dcim.models import Device
from ipam.models import IPAddress
from netbox.filtersets import PrimaryModelFilterSet
from utilities.filtersets import register_filterset
from virtualization.models import Cluster, VirtualDisk, VirtualMachine

from .choices import DatastoreTypeChoices
from .models import LUN, Datastore, Initiator, Portal, Target


def by_id(field, queryset, label):
    return django_filters.ModelMultipleChoiceFilter(field_name=field, queryset=queryset, label=label)


class PluginFilterSet(PrimaryModelFilterSet):
    search_fields = ()

    def search(self, queryset, name, value):
        if not (value := value.strip()):
            return queryset
        query = Q(description__icontains=value)
        for field in self.search_fields:
            query |= Q(**{f'{field}__icontains': value})
        return queryset.filter(query).distinct()


class HostFilterSet(PluginFilterSet):
    device_id = by_id('device', Device.objects.all(), _('Device (ID)'))
    virtual_machine_id = by_id('virtual_machine', VirtualMachine.objects.all(), _('Virtual machine (ID)'))


@register_filterset
class TargetFilterSet(HostFilterSet):
    search_fields = ('name', 'iqn', 'device__name', 'virtual_machine__name')

    class Meta:
        model = Target
        fields = ('id', 'name', 'iqn', 'description')


@register_filterset
class PortalFilterSet(PluginFilterSet):
    search_fields = ('target__name', 'target__iqn', 'ip_address__address')
    target_id = by_id('target', Target.objects.all(), _('Target (ID)'))
    ip_address_id = by_id('ip_address', IPAddress.objects.all(), _('IP address (ID)'))

    class Meta:
        model = Portal
        fields = ('id', 'port', 'description')


@register_filterset
class LUNFilterSet(PluginFilterSet):
    search_fields = ('name', 'wwid', 'target__name', 'target__iqn')
    target_id = by_id('target', Target.objects.all(), _('Target (ID)'))
    initiator_id = by_id('initiators', Initiator.objects.all(), _('Initiator (ID)'))

    class Meta:
        model = LUN
        fields = ('id', 'name', 'number', 'size', 'wwid', 'description')


@register_filterset
class InitiatorFilterSet(HostFilterSet):
    search_fields = ('iqn', 'device__name', 'virtual_machine__name')
    lun_id = by_id('luns', LUN.objects.all(), _('LUN (ID)'))

    class Meta:
        model = Initiator
        fields = ('id', 'iqn', 'description')


@register_filterset
class DatastoreFilterSet(PluginFilterSet):
    search_fields = ('name', 'cluster__name', 'lun__name')
    type = django_filters.MultipleChoiceFilter(choices=DatastoreTypeChoices, label=_('Type'))
    cluster_id = by_id('cluster', Cluster.objects.all(), _('Cluster (ID)'))
    lun_id = by_id('lun', LUN.objects.all(), _('LUN (ID)'))
    virtual_disk_id = by_id('virtual_disks', VirtualDisk.objects.all(), _('Virtual disk (ID)'))
    virtual_machine_id = by_id(
        'virtual_disks__virtual_machine', VirtualMachine.objects.all(), _('Virtual machine (ID)'),
    )

    class Meta:
        model = Datastore
        fields = ('id', 'name', 'proxmox_storage', 'description')
