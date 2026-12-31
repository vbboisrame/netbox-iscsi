"""
Optional bridge with netbox-proxbox. Proxbox records on which Proxmox storage each virtual disk lives; a datastore with
a "Proxmox storage" name follows it: its disks are added and removed at each synchronization.
"""
from django.apps import apps
from django.db import transaction
from django.db.models.signals import post_save


def disk_states():
    return apps.get_model('netbox_proxbox', 'ProxboxVirtualDiskSyncState').objects.filter(proxbox_storage__isnull=False)


def move_disk(disk, cluster_id, storage):
    """Put a disk on the datastore that matches its Proxmox storage. Datastores filled by hand are left alone."""
    from .models import Datastore

    target = Datastore.objects.filter(cluster_id=cluster_id, proxmox_storage=storage).first()
    current = list(Datastore.objects.filter(virtual_disks=disk))
    if current == ([target] if target else []):
        return
    with transaction.atomic():
        for datastore in current:
            if datastore != target and (target or datastore.proxmox_storage):
                datastore.snapshot()
                datastore.virtual_disks.remove(disk)
        if target and target not in current:
            target.snapshot()
            target.virtual_disks.add(disk)


def refresh_datastore(datastore):
    """Apply what Proxbox already knows to a datastore that was just created or changed."""
    known = disk_states().select_related('virtual_disk', 'proxbox_storage')
    here = known.filter(proxbox_storage__cluster=datastore.cluster_id, proxbox_storage__name=datastore.proxmox_storage)
    for state in here | known.filter(virtual_disk__in=datastore.virtual_disks.all()):
        move_disk(state.virtual_disk, state.proxbox_storage.cluster_id, state.proxbox_storage.name)


def on_disk_state(instance, raw=False, **kwargs):
    if not raw and instance.proxbox_storage:
        move_disk(instance.virtual_disk, instance.proxbox_storage.cluster_id, instance.proxbox_storage.name)


def on_datastore(instance, raw=False, **kwargs):
    # After the commit: a form writes the list of disks after it has saved the datastore
    if not raw and instance.proxmox_storage:
        transaction.on_commit(lambda: refresh_datastore(instance))


def connect():
    from .models import Datastore

    try:
        state = apps.get_model('netbox_proxbox', 'ProxboxVirtualDiskSyncState')
    except LookupError:
        return
    post_save.connect(on_disk_state, sender=state, dispatch_uid='netbox_iscsi_disk_state')
    post_save.connect(on_datastore, sender=Datastore, dispatch_uid='netbox_iscsi_datastore')
