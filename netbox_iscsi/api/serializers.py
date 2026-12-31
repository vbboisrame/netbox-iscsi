from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from dcim.api.serializers import DeviceSerializer
from ipam.api.serializers import IPAddressSerializer
from netbox.api.fields import SerializedPKRelatedField
from netbox.api.serializers import PrimaryModelSerializer
from virtualization.api.serializers import ClusterSerializer, VirtualDiskSerializer, VirtualMachineSerializer
from virtualization.models import VirtualDisk

from ..models import LUN, Datastore, Initiator, Portal, Target

HEAD = ('id', 'url', 'display_url', 'display')
TAIL = ('description', 'owner', 'comments', 'tags', 'custom_fields', 'created', 'last_updated')
BRIEF = ('id', 'url', 'display', 'description')


class TargetSerializer(PrimaryModelSerializer):
    device = DeviceSerializer(nested=True, required=False, allow_null=True, default=None)
    virtual_machine = VirtualMachineSerializer(nested=True, required=False, allow_null=True, default=None)

    class Meta:
        model = Target
        fields = (*HEAD, 'name', 'iqn', 'device', 'virtual_machine', *TAIL)
        brief_fields = (*BRIEF, 'name', 'iqn')


class PortalSerializer(PrimaryModelSerializer):
    target = TargetSerializer(nested=True)
    ip_address = IPAddressSerializer(nested=True)

    class Meta:
        model = Portal
        fields = (*HEAD, 'target', 'ip_address', 'port', *TAIL)
        brief_fields = (*BRIEF, 'port')


class LUNSerializer(PrimaryModelSerializer):
    target = TargetSerializer(nested=True)

    class Meta:
        model = LUN
        fields = (*HEAD, 'target', 'name', 'number', 'size', 'wwid', *TAIL)
        brief_fields = (*BRIEF, 'name', 'number')


class InitiatorSerializer(PrimaryModelSerializer):
    device = DeviceSerializer(nested=True, required=False, allow_null=True, default=None)
    virtual_machine = VirtualMachineSerializer(nested=True, required=False, allow_null=True, default=None)
    luns = SerializedPKRelatedField(
        queryset=LUN.objects.all(), serializer=LUNSerializer, nested=True, required=False, many=True,
    )

    class Meta:
        model = Initiator
        fields = (*HEAD, 'iqn', 'device', 'virtual_machine', 'luns', *TAIL)
        brief_fields = (*BRIEF, 'iqn')


class DatastoreSerializer(PrimaryModelSerializer):
    cluster = ClusterSerializer(nested=True, required=False, allow_null=True, default=None)
    lun = LUNSerializer(nested=True, required=False, allow_null=True, default=None)
    virtual_disks = SerializedPKRelatedField(
        queryset=VirtualDisk.objects.all(), serializer=VirtualDiskSerializer, nested=True, required=False, many=True,
    )

    class Meta:
        model = Datastore
        fields = (*HEAD, 'name', 'type', 'cluster', 'lun', 'virtual_disks', 'proxmox_storage', *TAIL)
        brief_fields = (*BRIEF, 'name', 'type')

    def validate(self, data):
        if disks := data.get('virtual_disks'):
            try:
                (self.instance or Datastore()).check_disks(disks)
            except DjangoValidationError as e:
                raise serializers.ValidationError(e.message_dict) from e
        return super().validate(data)
