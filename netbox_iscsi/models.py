from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from netbox.models import PrimaryModel

from .choices import DatastoreTypeChoices

__all__ = ('Datastore', 'Initiator', 'LUN', 'Portal', 'Target')

# RFC 3720: iqn.<yyyy-mm>.<reversed domain>[:<name>], or an EUI-64 / NAA identifier
validate_iscsi_name = RegexValidator(
    r'^(iqn\.\d{4}-\d{2}\.[^\s:]+(:\S+)?|eui\.[0-9A-Fa-f]{16}|naa\.([0-9A-Fa-f]{16}|[0-9A-Fa-f]{32}))$',
    _('Enter a valid iSCSI name (iqn., eui. or naa.).'),
)


class PluginModel(PrimaryModel):
    class Meta:
        abstract = True

    def get_absolute_url(self):
        return reverse(f'plugins:netbox_iscsi:{self._meta.model_name}', args=[self.pk])


class HostedModel(PluginModel):
    """
    An iSCSI node carried by either a device or a virtual machine.
    """
    device = models.ForeignKey(
        'dcim.Device', on_delete=models.CASCADE, related_name='iscsi_%(class)ss',
        blank=True, null=True, verbose_name=_('device'),
    )
    virtual_machine = models.ForeignKey(
        'virtualization.VirtualMachine', on_delete=models.CASCADE, related_name='iscsi_%(class)ss',
        blank=True, null=True, verbose_name=_('virtual machine'),
    )

    class Meta:
        abstract = True

    @property
    def host(self):
        return self.device or self.virtual_machine

    def clean(self):
        super().clean()
        if bool(self.device_id) == bool(self.virtual_machine_id):
            raise ValidationError(_('Select either a device or a virtual machine.'))


class Target(HostedModel):
    name = models.CharField(_('name'), max_length=100, unique=True)
    iqn = models.CharField('IQN', max_length=223, unique=True, validators=[validate_iscsi_name])

    clone_fields = ('device', 'virtual_machine')

    class Meta:
        ordering = ('name',)
        verbose_name = _('target')
        verbose_name_plural = _('targets')

    def __str__(self):
        return self.name


class Portal(PluginModel):
    target = models.ForeignKey(Target, on_delete=models.CASCADE, related_name='portals', verbose_name=_('target'))
    ip_address = models.ForeignKey(
        'ipam.IPAddress', on_delete=models.PROTECT, related_name='iscsi_portals', verbose_name=_('IP address'),
    )
    port = models.PositiveIntegerField(
        _('port'), default=3260, validators=[MinValueValidator(1), MaxValueValidator(65535)],
    )

    clone_fields = ('target', 'port')

    class Meta:
        ordering = ('target', 'ip_address', 'port')
        constraints = [
            models.UniqueConstraint(fields=('target', 'ip_address', 'port'), name='%(app_label)s_%(class)s_unique'),
        ]
        verbose_name = _('portal')
        verbose_name_plural = _('portals')

    def __str__(self):
        ip = self.ip_address.address.ip
        return f'[{ip}]:{self.port}' if ip.version == 6 else f'{ip}:{self.port}'

    def clean(self):
        super().clean()
        if self.target_id and self.ip_address_id:
            owner = getattr(self.ip_address.assigned_object, 'parent_object', None)
            if owner != self.target.host:
                raise ValidationError({'ip_address': _('This IP address is not assigned to the host of the target.')})


class LUN(PluginModel):
    target = models.ForeignKey(Target, on_delete=models.CASCADE, related_name='luns', verbose_name=_('target'))
    name = models.CharField(_('name'), max_length=100)
    number = models.PositiveIntegerField(_('number'), default=0, validators=[MaxValueValidator(16383)])
    size = models.PositiveIntegerField(_('size'), blank=True, null=True)
    wwid = models.CharField('WWID', max_length=64, blank=True)

    clone_fields = ('target',)

    class Meta:
        ordering = ('target', 'number')
        constraints = [
            models.UniqueConstraint(fields=('target', 'number'), name='%(app_label)s_%(class)s_unique'),
        ]
        verbose_name = 'LUN'
        verbose_name_plural = 'LUNs'

    def __str__(self):
        return self.name


class Initiator(HostedModel):
    iqn = models.CharField('IQN', max_length=223, unique=True, validators=[validate_iscsi_name])
    luns = models.ManyToManyField(LUN, related_name='initiators', blank=True, verbose_name='LUNs')

    class Meta:
        ordering = ('device__name', 'virtual_machine__name', 'iqn')
        verbose_name = _('initiator')
        verbose_name_plural = _('initiators')

    def __str__(self):
        return str(self.host or self.iqn)


class Datastore(PluginModel):
    name = models.CharField(_('name'), max_length=100)
    type = models.CharField(_('type'), max_length=30, choices=DatastoreTypeChoices, default='lvm')
    cluster = models.ForeignKey(
        'virtualization.Cluster', on_delete=models.PROTECT, related_name='iscsi_datastores',
        blank=True, null=True, verbose_name=_('cluster'),
    )
    lun = models.ForeignKey(
        LUN, on_delete=models.PROTECT, related_name='datastores', blank=True, null=True, verbose_name='LUN',
    )
    virtual_disks = models.ManyToManyField(
        'virtualization.VirtualDisk', related_name='iscsi_datastores', blank=True, verbose_name=_('virtual disks'),
    )
    proxmox_storage = models.CharField(
        _('Proxmox storage'), max_length=255, blank=True,
        help_text=_('Name of this storage in Proxmox. With the Proxbox plugin, the virtual disks then follow it.'),
    )

    clone_fields = ('type', 'cluster', 'lun')

    class Meta:
        ordering = ('name',)
        constraints = [
            models.UniqueConstraint(
                fields=('cluster', 'name'), name='%(app_label)s_%(class)s_unique', nulls_distinct=False,
            ),
            models.UniqueConstraint(
                fields=('cluster', 'proxmox_storage'), condition=~models.Q(proxmox_storage=''),
                name='%(app_label)s_%(class)s_unique_proxmox_storage',
                violation_error_message=_('Another datastore of this cluster already uses this Proxmox storage.'),
            ),
        ]
        verbose_name = _('datastore')
        verbose_name_plural = _('datastores')

    def __str__(self):
        return self.name

    def get_type_color(self):
        return DatastoreTypeChoices.colors.get(self.type)

    def clean(self):
        super().clean()
        if self.proxmox_storage and not self.cluster_id:
            raise ValidationError({'cluster': _('Select the cluster of this Proxmox storage.')})

    def check_disks(self, disks):
        """
        A virtual disk lives on a single datastore. Called by the form and by the REST API, because a many-to-many
        relation cannot be validated in clean().
        """
        taken = Datastore.objects.filter(virtual_disks__in=disks).exclude(pk=self.pk).distinct()
        if taken:
            raise ValidationError({
                'virtual_disks': _('Some of these disks already are on another datastore: {names}').format(
                    names=', '.join(d.name for d in taken)
                )
            })
