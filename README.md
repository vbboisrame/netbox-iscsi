# NetBox iSCSI

NetBox plugin to document iSCSI multipath (MPIO) storage: targets, portals, LUNs, initiators, and the datastores that hold your virtual disks.

Paths are not typed in. They are worked out from what NetBox already knows: IP addresses, interfaces, VLANs and cables.

- **LUN page**: every path from each initiator to the target, with the switch ports in between. Click a NIC, a switch or one of its ports, a portal or the target to see what its failure would cut.
- **Checks**: single switch, single NIC, VLAN or MTU mismatch, missing cable.
- **Device page**: an *iSCSI impact* tab on hosts, switches and arrays, showing which LUNs, hosts and virtual machines are affected if it restarts or fails.
- **Virtual machine page**: a *Storage* tab showing which datastore, LUN and target hold its disks.
- **Virtual disk tables**: *Datastore* and *LUN* columns, to add with *Configure Table*. With Proxbox, a *Proxmox storage* column also names local storages.

![A LUN reached through two switches, one of them down](https://raw.githubusercontent.com/vbboisrame/netbox-iscsi/main/docs/lun.png)

![What restarting a host would cut](https://raw.githubusercontent.com/vbboisrame/netbox-iscsi/main/docs/impact.png)

Available in English and French.

## Compatibility

| Plugin | NetBox |
|---|---|
| 0.2, 0.3 | 4.7 (tested with 4.7.6) |

It needs no other plugin or library.

## Getting started

1. Document the interfaces, IP addresses, VLANs and cables of your storage network in NetBox, as usual.
2. Create the target, then its portals (IP address and port) and its LUNs.
3. Create one initiator per host and give it access to the LUNs.
4. Create the datastore on its LUN and pick the virtual disks it holds.

Each list can also be imported from CSV.

## With Proxbox (optional)

[netbox-proxbox](https://github.com/emersonfelipesp/netbox-proxbox) brings the virtual machines of a Proxmox cluster into NetBox. If it is installed, a datastore can follow a Proxmox storage: set its cluster and the name of the storage in Proxmox (*Proxmox storage*), for example `san-lvm`. Its virtual disks are then added and removed at each Proxbox synchronization. Datastores without this name stay under your control, unless one of their disks belongs to a storage that another datastore follows.

See [using NetBox iSCSI with Proxbox](https://github.com/vbboisrame/netbox-iscsi/blob/main/docs/proxbox.md) for the setup and what to watch.

## Related plugin

[netbox-storage-plugin](https://github.com/viroge/netbox-storage) documents storage pools, LUNs, datastores and VMDKs. This plugin focuses on the iSCSI side: targets, portals, initiators, the network paths between them and what a failure cuts.

## Limits

- Everything is documentation: the plugin never talks to the hosts or to the storage array.
- Between a host and the array, only the first switch on each side is shown.
- A datastore sits on one LUN at most.
- To list the virtual machines to move before restarting a host, fill in the device of each virtual machine.
- REST API only: the objects are not available in GraphQL yet.

## Install

Install the package in the virtual environment of NetBox:

```
source /opt/netbox/venv/bin/activate
pip install netbox-iscsi
```

Enable it in `configuration.py`:

```python
PLUGINS = ["netbox_iscsi"]
```

Then create its tables, collect its static files and restart NetBox:

```
cd /opt/netbox/netbox
python3 manage.py migrate
python3 manage.py collectstatic --no-input
sudo systemctl restart netbox netbox-rq
```

With Docker, follow [Using NetBox Plugins](https://github.com/netbox-community/netbox-docker/wiki/Using-Netbox-Plugins).

## Support

Report bugs, ask questions and suggest features in the [GitHub issues](https://github.com/vbboisrame/netbox-iscsi/issues).

## License

[Apache 2.0](https://github.com/vbboisrame/netbox-iscsi/blob/main/LICENSE)
