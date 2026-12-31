from django import forms
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from dcim.models import Device
from ipam.models import IPAddress
from netbox.forms import (
    PrimaryModelBulkEditForm, PrimaryModelFilterSetForm, PrimaryModelForm, PrimaryModelImportForm,
)
from utilities.forms import add_blank_choice
from utilities.forms.fields import (
    CSVChoiceField, CSVModelChoiceField, CSVModelMultipleChoiceField, DynamicModelChoiceField,
    DynamicModelMultipleChoiceField, TagFilterField,
)
from utilities.forms.rendering import FieldSet, TabbedGroups
from utilities.forms.utils import get_capacity_unit_label
from virtualization.models import Cluster, VirtualDisk, VirtualMachine

from .choices import DatastoreTypeChoices
from .models import LUN, Datastore, Initiator, Portal, Target


def size_label():
    return _('Size ({unit})').format(unit=get_capacity_unit_label(settings.DISK_BASE_UNIT))


HOST_TABS = TabbedGroups(
    FieldSet('device', name=_('Device')),
    FieldSet('virtual_machine', name=_('Virtual machine')),
)


#
# Object forms
#

class HostForm(PrimaryModelForm):
    device = DynamicModelChoiceField(queryset=Device.objects.all(), required=False, selector=True, label=_('Device'))
    virtual_machine = DynamicModelChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, selector=True, label=_('Virtual machine'),
    )


class TargetForm(HostForm):
    fieldsets = (
        FieldSet('name', 'iqn', 'description', 'tags', name=_('Target')),
        FieldSet(HOST_TABS, name=_('Host')),
    )

    class Meta:
        model = Target
        fields = ('name', 'iqn', 'device', 'virtual_machine', 'description', 'owner', 'comments', 'tags')


class PortalForm(PrimaryModelForm):
    target = DynamicModelChoiceField(queryset=Target.objects.all(), label=_('Target'))
    ip_address = DynamicModelChoiceField(queryset=IPAddress.objects.all(), selector=True, label=_('IP address'))

    fieldsets = (FieldSet('target', 'ip_address', 'port', 'description', 'tags', name=_('Portal')),)

    class Meta:
        model = Portal
        fields = ('target', 'ip_address', 'port', 'description', 'owner', 'comments', 'tags')


class LUNForm(PrimaryModelForm):
    target = DynamicModelChoiceField(queryset=Target.objects.all(), label=_('Target'))

    fieldsets = (FieldSet('target', 'name', 'number', 'size', 'wwid', 'description', 'tags', name='LUN'),)

    class Meta:
        model = LUN
        fields = ('target', 'name', 'number', 'size', 'wwid', 'description', 'owner', 'comments', 'tags')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['size'].label = size_label()


class InitiatorForm(HostForm):
    luns = DynamicModelMultipleChoiceField(queryset=LUN.objects.all(), required=False, label='LUNs')

    fieldsets = (
        FieldSet('iqn', 'luns', 'description', 'tags', name=_('Initiator')),
        FieldSet(HOST_TABS, name=_('Host')),
    )

    class Meta:
        model = Initiator
        fields = ('iqn', 'device', 'virtual_machine', 'luns', 'description', 'owner', 'comments', 'tags')


class DatastoreForm(PrimaryModelForm):
    cluster = DynamicModelChoiceField(queryset=Cluster.objects.all(), required=False, label=_('Cluster'))
    lun = DynamicModelChoiceField(queryset=LUN.objects.all(), required=False, label='LUN')
    virtual_disks = DynamicModelMultipleChoiceField(
        queryset=VirtualDisk.objects.all(), required=False, label=_('Virtual disks'),
        context={'parent': 'virtual_machine'},
    )

    fieldsets = (
        FieldSet('name', 'type', 'cluster', 'lun', 'description', 'tags', name=_('Datastore')),
        FieldSet('virtual_disks', 'proxmox_storage', name=_('Content')),
    )

    class Meta:
        model = Datastore
        fields = (
            'name', 'type', 'cluster', 'lun', 'virtual_disks', 'proxmox_storage', 'description', 'owner', 'comments', 'tags',
        )

    def clean(self):
        super().clean()
        if disks := self.cleaned_data.get('virtual_disks'):
            self.instance.check_disks(disks)


#
# Filter forms
#

class HostFilterForm(PrimaryModelFilterSetForm):
    device_id = DynamicModelMultipleChoiceField(queryset=Device.objects.all(), required=False, label=_('Device'))
    virtual_machine_id = DynamicModelMultipleChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, label=_('Virtual machine'),
    )


class TargetFilterForm(HostFilterForm):
    model = Target
    fieldsets = (
        FieldSet('q', 'filter_id', 'tag'),
        FieldSet('device_id', 'virtual_machine_id', name=_('Host')),
    )
    tag = TagFilterField(model)


class PortalFilterForm(PrimaryModelFilterSetForm):
    model = Portal
    fieldsets = (FieldSet('q', 'filter_id', 'tag'), FieldSet('target_id', name=_('Attributes')))
    target_id = DynamicModelMultipleChoiceField(queryset=Target.objects.all(), required=False, label=_('Target'))
    tag = TagFilterField(model)


class LUNFilterForm(PrimaryModelFilterSetForm):
    model = LUN
    fieldsets = (FieldSet('q', 'filter_id', 'tag'), FieldSet('target_id', name=_('Attributes')))
    target_id = DynamicModelMultipleChoiceField(queryset=Target.objects.all(), required=False, label=_('Target'))
    tag = TagFilterField(model)


class InitiatorFilterForm(HostFilterForm):
    model = Initiator
    fieldsets = (
        FieldSet('q', 'filter_id', 'tag'),
        FieldSet('device_id', 'virtual_machine_id', 'lun_id', name=_('Attributes')),
    )
    lun_id = DynamicModelMultipleChoiceField(queryset=LUN.objects.all(), required=False, label='LUN')
    tag = TagFilterField(model)


class DatastoreFilterForm(PrimaryModelFilterSetForm):
    model = Datastore
    fieldsets = (
        FieldSet('q', 'filter_id', 'tag'),
        FieldSet('type', 'cluster_id', 'lun_id', 'virtual_machine_id', name=_('Attributes')),
    )
    type = forms.MultipleChoiceField(choices=DatastoreTypeChoices, required=False, label=_('Type'))
    cluster_id = DynamicModelMultipleChoiceField(queryset=Cluster.objects.all(), required=False, label=_('Cluster'))
    lun_id = DynamicModelMultipleChoiceField(queryset=LUN.objects.all(), required=False, label='LUN')
    virtual_machine_id = DynamicModelMultipleChoiceField(
        queryset=VirtualMachine.objects.all(), required=False, label=_('Virtual machine'),
    )
    tag = TagFilterField(model)


#
# Bulk import forms
#

class HostImportForm(PrimaryModelImportForm):
    device = CSVModelChoiceField(
        queryset=Device.objects.all(), to_field_name='name', required=False, label=_('Device'),
    )
    virtual_machine = CSVModelChoiceField(
        queryset=VirtualMachine.objects.all(), to_field_name='name', required=False, label=_('Virtual machine'),
    )


class TargetImportForm(HostImportForm):
    class Meta:
        model = Target
        fields = ('name', 'iqn', 'device', 'virtual_machine', 'description', 'owner', 'comments', 'tags')


class PortalImportForm(PrimaryModelImportForm):
    target = CSVModelChoiceField(queryset=Target.objects.all(), to_field_name='name', label=_('Target'))
    ip_address = CSVModelChoiceField(
        queryset=IPAddress.objects.all(), to_field_name='address', label=_('IP address'),
        help_text=_('With its mask, for example 192.0.2.10/24'),
    )
    port = forms.IntegerField(required=False, label=_('Port'), help_text=_('3260 if left out'))

    class Meta:
        model = Portal
        fields = ('target', 'ip_address', 'port', 'description', 'owner', 'comments', 'tags')

    def clean_port(self):
        port = self.cleaned_data['port']
        return Portal._meta.get_field('port').default if port is None else port


class LUNImportForm(PrimaryModelImportForm):
    target = CSVModelChoiceField(queryset=Target.objects.all(), to_field_name='name', label=_('Target'))

    class Meta:
        model = LUN
        fields = ('target', 'name', 'number', 'size', 'wwid', 'description', 'owner', 'comments', 'tags')


class InitiatorImportForm(HostImportForm):
    luns = CSVModelMultipleChoiceField(
        queryset=LUN.objects.all(), to_field_name='name', required=False, label='LUNs',
        help_text=_('LUN names separated by commas, in double quotes'),
    )

    class Meta:
        model = Initiator
        fields = ('iqn', 'device', 'virtual_machine', 'luns', 'description', 'owner', 'comments', 'tags')


class DatastoreImportForm(PrimaryModelImportForm):
    type = CSVChoiceField(choices=DatastoreTypeChoices, label=_('Type'))
    cluster = CSVModelChoiceField(
        queryset=Cluster.objects.all(), to_field_name='name', required=False, label=_('Cluster'),
    )
    lun = CSVModelChoiceField(queryset=LUN.objects.all(), to_field_name='name', required=False, label='LUN')

    class Meta:
        model = Datastore
        fields = ('name', 'type', 'cluster', 'lun', 'proxmox_storage', 'description', 'owner', 'comments', 'tags')


#
# Bulk edit forms
#

class TargetBulkEditForm(PrimaryModelBulkEditForm):
    model = Target
    fieldsets = (FieldSet('description'),)
    nullable_fields = ('description', 'comments')


class PortalBulkEditForm(PrimaryModelBulkEditForm):
    model = Portal
    port = forms.IntegerField(min_value=1, max_value=65535, required=False, label=_('Port'))
    fieldsets = (FieldSet('port', 'description'),)
    nullable_fields = ('description', 'comments')


class LUNBulkEditForm(PrimaryModelBulkEditForm):
    model = LUN
    size = forms.IntegerField(min_value=0, required=False, label=_('Size'))
    fieldsets = (FieldSet('size', 'description'),)
    nullable_fields = ('size', 'description', 'comments')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['size'].label = size_label()


class InitiatorBulkEditForm(PrimaryModelBulkEditForm):
    model = Initiator
    fieldsets = (FieldSet('description'),)
    nullable_fields = ('description', 'comments')


class DatastoreBulkEditForm(PrimaryModelBulkEditForm):
    model = Datastore
    type = forms.ChoiceField(choices=add_blank_choice(DatastoreTypeChoices), required=False, label=_('Type'))
    cluster = DynamicModelChoiceField(queryset=Cluster.objects.all(), required=False, label=_('Cluster'))
    lun = DynamicModelChoiceField(queryset=LUN.objects.all(), required=False, label='LUN')
    fieldsets = (FieldSet('type', 'cluster', 'lun', 'description'),)
    nullable_fields = ('cluster', 'lun', 'description', 'comments')
