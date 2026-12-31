from django.utils.translation import gettext_lazy as _

from utilities.choices import ChoiceSet


class DatastoreTypeChoices(ChoiceSet):
    key = 'Datastore.type'

    CHOICES = [
        ('lvm', 'LVM', 'blue'),
        ('lvm-thin', 'LVM-thin', 'cyan'),
        ('vmfs', 'VMFS', 'green'),
        ('csv', 'Cluster Shared Volume', 'purple'),
        ('zfs', 'ZFS', 'orange'),
        ('other', _('Other'), 'gray'),
    ]
