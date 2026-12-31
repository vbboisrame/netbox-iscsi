"""
Work out the iSCSI paths of a LUN from the addresses, interfaces, VLANs and cables documented in NetBox.
"""
import re

from django.db.models import Q
from django.utils.translation import gettext as _

from dcim.models import Interface
from ipam.models import IPAddress

MAX_DEPTH = 8


def physical_interfaces(interface):
    """
    Follow parent interfaces, then LAG members, down to the ports a cable plugs into.
    """
    if not isinstance(interface, Interface):
        return []
    for _i in range(MAX_DEPTH):
        if interface.parent is None:
            break
        interface = interface.parent
    if interface.is_lag:
        return list(interface.member_interfaces.all())
    return [] if interface.is_virtual else [interface]


def switch_ports(interfaces):
    ports = []
    for interface in interfaces:
        ports += [p for p in interface.connected_endpoints or [] if isinstance(p, Interface)]
    return ports


def link_speed(*interfaces):
    """
    Slowest known speed, in Mbit/s, from the speed field or the interface type (1000base-t, 2.5gbase-t...).
    """
    speeds = []
    for interface in interfaces:
        if interface.speed:
            speeds.append(interface.speed / 1000)
        elif m := re.match(r'(\d+(?:\.\d+)?)(g?)base', interface.type or ''):
            speeds.append(float(m[1]) * (1000 if m[2] else 1))
    if not speeds:
        return ''
    speed = min(speeds)
    return f'{speed / 1000:g} Gbit/s' if speed >= 1000 else f'{speed:g} Mbit/s'


def carries(port, vlan):
    return port.mode == 'tagged-all' or port.untagged_vlan_id == vlan.pk or vlan in port.tagged_vlans.all()


def host_addresses(host_object):
    lookup = {'interface__device': host_object.device} if host_object.device_id else {
        'vminterface__virtual_machine': host_object.virtual_machine
    }
    return IPAddress.objects.filter(**lookup)


def get_paths(lun, user=None):
    """
    Return one dictionary per initiator, each with its paths to the portals of the target.
    """
    def visible(queryset):
        return queryset.restrict(user, 'view') if user else queryset

    portals = []
    for portal in lun.target.portals.select_related('ip_address__vrf'):
        interface = portal.ip_address.assigned_object
        nics = physical_interfaces(interface)
        portals.append((portal, interface, nics, switch_ports(nics)))

    hosts = []
    for initiator in visible(lun.initiators.select_related('device', 'virtual_machine')):
        addresses = list(visible(host_addresses(initiator)))
        paths, unreachable = [], []
        for index, (portal, t_interface, t_nics, t_ports) in enumerate(portals):
            found = False
            for ip in addresses:
                if ip.vrf_id != portal.ip_address.vrf_id or portal.ip_address.address.ip not in ip.address.cidr:
                    continue
                found = True
                interface = ip.assigned_object
                nics = physical_interfaces(interface)
                ports = switch_ports(nics)
                paths.append({
                    'portal': portal, 'index': index, 'ip': ip, 'interface': interface, 'nics': nics, 'ports': ports,
                    't_interface': t_interface, 't_nics': t_nics, 't_ports': t_ports,
                    'vlan': interface.untagged_vlan, 't_vlan': getattr(t_interface, 'untagged_vlan', None),
                })
            if not found:
                unreachable.append(portal)
        paths.sort(key=lambda p: ([n.name for n in p['nics']], p['index']))
        hosts.append({'initiator': initiator, 'paths': paths, 'unreachable': unreachable})
    return hosts


def path_switches(path):
    switches = []
    for port in path['ports'] + path['t_ports']:
        if port.device not in switches:
            switches.append(port.device)
    return switches


def get_checks(lun, hosts):
    """
    Return (level, title, detail) tuples; level is 'ok', 'info' or 'bad'.
    """
    checks = []
    paths = [p for h in hosts for p in h['paths']]

    for host in hosts:
        if host['unreachable']:
            checks.append(('bad', _('Portal without a path'), _('{host} has no address facing {portals}.').format(
                host=host['initiator'], portals=', '.join(str(p) for p in host['unreachable']))))
    if not paths:
        checks.append(('bad', _('No path'), _('No initiator reaches this LUN.')))
        return checks

    # Cabling
    if missing := [p for p in paths if not (p['ports'] and p['t_ports'])]:
        names = sorted({str(i.device) + ' ' + i.name for p in missing for side, i in
                        ((p['ports'], p['interface']), (p['t_ports'], p['t_interface']))
                        if not side and isinstance(i, Interface)})
        checks.append(('info', _('Missing cable'), ', '.join(names) or _('Virtual interfaces only.')))
    else:
        switches = [set(path_switches(p)) for p in paths]
        if common := set.intersection(*switches):
            checks.append(('info', _('Single switch'), _('All {count} paths go through {name}.').format(
                count=len(paths), name=', '.join(sorted(s.name for s in common)))))
        else:
            checks.append(('ok', _('Switches'), _('No switch carries all the paths.')))

    # Network cards of each host
    if single := [str(h['initiator']) for h in hosts if h['paths']
                  and len({frozenset(n.pk for n in p['nics']) for p in h['paths'] if p['nics']}) < 2]:
        checks.append(('info', _('Single network card'), ', '.join(single)))
    else:
        checks.append(('ok', _('Network cards'), _('Each host uses at least two.')))

    # VLANs
    wrong, unknown = [], False
    for p in paths:
        if not (p['vlan'] and p['t_vlan']):
            unknown = True
        elif p['vlan'] != p['t_vlan'] or not all(carries(port, p['vlan']) for port in p['ports'] + p['t_ports']):
            wrong.append(f'{p["interface"].parent_object} {p["interface"].name}')
    if wrong:
        checks.append(('bad', _('VLAN mismatch'), ', '.join(wrong)))
    elif unknown:
        checks.append(('info', 'VLAN', _('Not documented on every path.')))
    else:
        checks.append(('ok', 'VLAN', _('Same at both ends and allowed on the switch ports.')))

    # MTU
    wrong, unknown, values = [], False, set()
    for p in paths:
        mtus = {i.mtu for i in [p['interface'], *p['nics'], *p['ports'], p['t_interface'], *p['t_nics'], *p['t_ports']]}
        unknown |= None in mtus
        mtus.discard(None)
        values |= mtus
        if len(mtus) > 1:
            wrong.append(f'{p["interface"].parent_object} {p["interface"].name}')
    if wrong:
        checks.append(('bad', _('MTU mismatch'), ', '.join(wrong)))
    elif unknown:
        checks.append(('info', 'MTU', _('Not documented on every path.')))
    else:
        checks.append(('ok', 'MTU', _('{mtu} from end to end.').format(mtu=', '.join(str(v) for v in sorted(values)))))
    return checks


def port_key(ports):
    return 'e' + '-'.join(str(p.pk) for p in ports) if ports else ''


def serialize(lun, hosts, machines):
    """
    Plain data for the path diagram (static/netbox_iscsi/paths.js).
    """
    result = []
    for host in hosts:
        rows = []
        for p in host['paths']:
            rows.append({
                'color': p['index'] % 6,
                'interface': p['interface'].name,
                'ip': str(p['ip'].address),
                'nic': ' + '.join(n.name for n in p['nics']) or p['interface'].name,
                'nic_key': 'n' + '-'.join(str(n.pk) for n in p['nics']) if p['nics']
                           else f'i{p["interface"].parent_object.pk}-{p["interface"].pk}',
                'vlan': f'VLAN {p["vlan"].vid}' if p['vlan'] else '',
                'vlan_name': p['vlan'].name if p['vlan'] else '',
                'speed': link_speed(*p['nics'], *p['ports']),
                't_speed': link_speed(*p['t_nics'], *p['t_ports']),
                'port': ' + '.join(x.name for x in p['ports']),
                'port_key': port_key(p['ports']),
                't_port': ' + '.join(x.name for x in p['t_ports']),
                't_port_key': port_key(p['t_ports']),
                'switches': [{'key': f's{s.pk}', 'name': s.name} for s in path_switches(p)],
                'portal': str(p['portal']),
                'portal_key': f'p{p["portal"].pk}',
                't_interface': getattr(p['t_interface'], 'name', ''),
            })
        result.append({'name': str(host['initiator']), 'rows': rows})
    return {
        'hosts': result,
        'target': str(lun.target.host),
        'machines': machines,
        'text': {
            'paths': _('Paths: {n}'),
            'initiator': _('Initiator'),
            'target': _('Target'),
            'down': _('Down'),
            'switches': _('Switches'),
            'no_cable': _('No cable'),
            'reset': _('Restore all'),
            'all_ok': _('Every host has all its paths'),
            'hint': _('Click a network card, a switch or one of its ports, a portal or the target to simulate its failure.'),
            'none': _('No path left'),
            'none_detail': _('Virtual machines losing their disks: {n}'),
            'host_lost': _('Cut off from the LUN: {names}'),
            'host_lost_detail': _('Their virtual machines have to move to another host.'),
            'degraded': _('No virtual machine is cut off'),
            'left': _('{name}: {n} of {total} paths left'),
            'empty': _('No path found for this host.'),
        },
    }
