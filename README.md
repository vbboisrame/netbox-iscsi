# NetBox iSCSI

NetBox plugin to document iSCSI multipath (MPIO) storage: targets, portals, LUNs, initiators, and the datastores that hold your virtual disks.

Paths are not typed in. They are worked out from what NetBox already knows: IP addresses, interfaces, VLANs and cables.

- **LUN page**: every path from each initiator to the target, with the switch ports in between. Click a NIC, a switch or one of its ports, a portal or the target to see what its failure would cut.
- **Checks**: single switch, single NIC, VLAN or MTU mismatch, missing cable.
- **Virtual machine page**: a *Storage* tab showing which datastore, LUN and target hold its disks.

Requires NetBox 4.7.

## Limits

- Everything is documentation: the plugin never talks to the hosts or to the storage array.
- Between a host and the array, only the first switch on each side is shown.
- A datastore sits on one LUN at most.

## Install

```
pip install netbox-iscsi
```

```python
PLUGINS = ["netbox_iscsi"]
```

Then run `manage.py migrate` and `manage.py collectstatic`.
