# Using NetBox iSCSI with Proxbox

[netbox-proxbox](https://github.com/emersonfelipesp/netbox-proxbox) brings the virtual machines and disks of a Proxmox cluster into NetBox. NetBox iSCSI describes what is behind a shared storage: datastore, LUN, target and network paths. Together, each virtual disk is linked to its LUN and stays up to date.

Proxbox is optional: NetBox iSCSI works without it.

Tested with NetBox 4.7.6, netbox-iscsi 0.3.0 and netbox-proxbox 0.0.34.post3.

## Before you start

- Proxbox is installed, and a first synchronization has created your cluster, virtual machines and virtual disks.
- The target and LUN behind your Proxmox storage are documented in NetBox iSCSI.

If you already have a NetBox with hand-written data, read [Things to watch with Proxbox](#things-to-watch-with-proxbox) **before** the first synchronization, and try it on a copy.

## Link a datastore to a Proxmox storage

1. In Proxmox, note the name of the storage, for example `san-lvm` (*Datacenter > Storage*).
2. In NetBox, open *iSCSI storage > Datastores* and create the datastore, or edit it.
3. Fill in:
   - **LUN**: the LUN behind this storage;
   - **Cluster**: the cluster that Proxbox synchronizes;
   - **Proxmox storage**: the name from step 1, written exactly the same way.
4. Save.

The disks that Proxbox already knows on this storage are added right away. There is no need to select them by hand.

Then, at each Proxbox synchronization:

- a new disk on this storage is added to the datastore;
- a disk moved to another storage is removed from it, and added to the datastore of the new storage if there is one.

A datastore with no *Proxmox storage* is left as you filled it, unless one of its disks is on a storage that another datastore follows. Within a cluster, only one datastore can follow a given Proxmox storage.

## Check the result

![A virtual machine with one disk on iSCSI and one on local storage](proxbox.png)

- **Virtual machine > Storage** shows the datastore, LUN, target and hosts, then every disk of the machine with its Proxmox storage. Disks without a datastore are marked *Not on iSCSI*. The tab only appears if at least one disk is on a datastore.
- **Virtual disk lists** can show three more columns: *Proxmox storage*, *Datastore* and *LUN*. Add them once with *Configure Table*. *Proxmox storage* also names local storages.

Proxmox drives such as cloud-init or CD-ROM images may appear as disks without a size. They follow their storage like any other disk.

## Things to watch with Proxbox

These come from Proxbox, not from this plugin. They were seen with version 0.0.34.post3 and may be different in yours.

**Hand-written virtual machines may be duplicated.** Proxbox creates its own cluster and does not match existing machines by name alone. Back up the database and try on a copy first.

**Node type and role may be replaced.** To keep yours, turn off *Overwrite device type* and *Overwrite device role* in the Proxbox settings before synchronizing.

**Node port types may be replaced.** The network interfaces stage set physical ports to *Other*, even with *Sync node interfaces* turned off. When you schedule a synchronization, select the stages you need and leave out *Network Interfaces*.

**The Proxmox card of a virtual machine may fail** with `TypeError("'ProxmoxEndpoint' object is not callable")`. This is a Proxbox bug, fixed in its source code but not released at the time of writing. The rest of the page works.
