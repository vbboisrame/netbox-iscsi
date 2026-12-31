from unittest import skipUnless

from django.apps import apps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override
from rest_framework.test import APIClient

from dcim.models import Cable, Device, DeviceRole, DeviceType, Interface, Manufacturer, Site
from ipam.models import VLAN, IPAddress
from users.models import ObjectPermission, User
from virtualization.models import Cluster, ClusterType, VirtualDisk, VirtualMachine

from ..models import LUN, Datastore, Initiator, Portal, Target
from ..proxbox import move_disk
from ..topology import get_checks, get_impact, get_paths, related_luns, serialize

MODELS = {'target': Target, 'portal': Portal, 'lun': LUN, 'initiator': Initiator, 'datastore': Datastore}


class PluginTestCase(TestCase):
    """
    One host with two network cards, one VLAN on each, one switch, and an array with two ports.
    """
    @classmethod
    def setUpTestData(cls):
        site = Site.objects.create(name='Site', slug='site')
        maker = Manufacturer.objects.create(name='Maker', slug='maker')
        cls.device_kwargs = {
            'site': site, 'device_type': DeviceType.objects.create(manufacturer=maker, model='Model', slug='model'),
            'role': DeviceRole.objects.create(name='Role', slug='role'),
        }
        cls.host, cls.switch, cls.array = (
            Device.objects.create(name=n, **cls.device_kwargs) for n in ('host', 'switch', 'array')
        )
        cls.vlans = [VLAN.objects.create(vid=v, name=f'iSCSI {v}') for v in (20, 21)]
        cls.target = Target.objects.create(name='target', iqn='iqn.2005-10.org.example:target', device=cls.array)
        cls.lun = LUN.objects.create(target=cls.target, name='lun0', number=0, size=1024)
        cls.initiator = Initiator.objects.create(iqn='iqn.1993-08.org.example:host', device=cls.host)
        cls.initiator.luns.add(cls.lun)
        cls.subinterfaces, cls.host_ports, cls.array_ports = [], [], []
        for n, vlan in enumerate(cls.vlans):
            nic = cls.interface(cls.host, f'nic{n}')
            sub = cls.interface(cls.host, f'nic{n}.{vlan.vid}', type='virtual', parent=nic, mode='access', untagged_vlan=vlan)
            port = cls.interface(cls.switch, f'ether{n}', mode='tagged')
            port.tagged_vlans.add(vlan)
            array_port = cls.interface(cls.switch, f'ether1{n}', mode='access', untagged_vlan=vlan)
            array_nic = cls.interface(cls.array, f'eno{n}', untagged_vlan=vlan, mode='access')
            cls.cable(nic, port)
            cls.cable(array_nic, array_port)
            IPAddress.objects.create(address=f'192.0.{vlan.vid}.11/24', assigned_object=sub)
            ip = IPAddress.objects.create(address=f'192.0.{vlan.vid}.1/24', assigned_object=array_nic)
            Portal.objects.create(target=cls.target, ip_address=ip)
            cls.subinterfaces.append(sub)
            cls.host_ports.append(port)
            cls.array_ports.append(array_port)
        cluster = Cluster.objects.create(name='cluster', type=ClusterType.objects.create(name='type', slug='type'))
        cls.vm = VirtualMachine.objects.create(name='vm', cluster=cluster)
        cls.disk = VirtualDisk.objects.create(virtual_machine=cls.vm, name='scsi0', size=512)
        cls.datastore = Datastore.objects.create(name='store', lun=cls.lun, cluster=cluster)
        cls.datastore.virtual_disks.add(cls.disk)
        cls.admin = User.objects.create_superuser(username='admin')

    @staticmethod
    def interface(device, name, type='1000base-t', **kwargs):
        return Interface.objects.create(device=device, name=name, type=type, mtu=9000, **kwargs)

    @staticmethod
    def cable(a, b):
        cable = Cable(a_terminations=[a], b_terminations=[b])
        cable.save()
        return cable

    def checks(self):
        lun = LUN.objects.get(pk=self.lun.pk)
        with override('en'):
            return {title: level for level, title, _ in get_checks(lun, get_paths(lun))}


class TopologyTest(PluginTestCase):
    def test_paths(self):
        host, = get_paths(self.lun)
        self.assertEqual(
            [([n.name for n in p['nics']], [x.name for x in p['ports']], [x.name for x in p['t_ports']],
              p['vlan'].vid) for p in host['paths']],
            [(['nic0'], ['ether0'], ['ether10'], 20), (['nic1'], ['ether1'], ['ether11'], 21)],
        )
        self.assertEqual(self.checks(), {'Single switch': 'info', 'Network cards': 'ok', 'VLAN': 'ok', 'MTU': 'ok'})
        data = serialize(self.lun, [host], 1)
        row = data['hosts'][0]['rows'][0]
        self.assertEqual(row['speed'], '1 Gbit/s')
        self.assertEqual(
            (row['port_key'], row['t_port_key']), (f'e{self.host_ports[0].pk}', f'e{self.array_ports[0].pk}'),
        )

    def test_vlan_not_allowed_on_switch_port(self):
        self.host_ports[0].tagged_vlans.clear()
        self.assertEqual(self.checks()['VLAN mismatch'], 'bad')

    def test_mtu(self):
        Interface.objects.filter(pk=self.array_ports[1].pk).update(mtu=1500)
        self.assertEqual(self.checks()['MTU mismatch'], 'bad')

    def test_mtu_unknown(self):
        Interface.objects.filter(pk=self.array_ports[1].pk).update(mtu=None)
        self.assertEqual(self.checks()['MTU'], 'info')

    def test_missing_cable(self):
        Cable.objects.first().delete()
        checks = self.checks()
        self.assertEqual(checks['Missing cable'], 'info')
        self.assertNotIn('Single switch', checks)

    def test_portal_without_path(self):
        IPAddress.objects.get(address='192.0.20.11/24').delete()
        checks = self.checks()
        self.assertEqual(checks['Portal without a path'], 'bad')
        self.assertEqual(checks['Single network card'], 'info')

    def test_two_switches(self):
        other = Device.objects.create(name='switch2', **self.device_kwargs)
        for port in (self.host_ports[1], self.array_ports[1]):
            Interface.objects.filter(pk=port.pk).update(device=other)
        self.assertEqual(self.checks()['Switches'], 'ok')

    def test_lag(self):
        nics = list(Interface.objects.filter(device=self.host, parent=None).order_by('name'))
        bond = self.interface(self.host, 'bond0', type='lag')
        Interface.objects.filter(pk__in=[n.pk for n in nics]).update(lag=bond)
        Interface.objects.filter(pk__in=[s.pk for s in self.subinterfaces]).update(parent=bond)
        host, = get_paths(self.lun)
        self.assertEqual([n.name for n in host['paths'][0]['nics']], ['nic0', 'nic1'])

    def test_no_initiator(self):
        self.initiator.luns.clear()
        self.assertEqual(self.checks(), {'No path': 'bad'})


class ImpactTest(PluginTestCase):
    def impact(self, device):
        return [(i['status'], [h['left'] for h in i['hosts']], [m.name for m in i['machines']])
                for i in get_impact(device)]

    def add_host(self):
        """
        A second host on the same VLANs, wired to its own ports of the switch.
        """
        host = Device.objects.create(name='host2', **self.device_kwargs)
        for n, vlan in enumerate(self.vlans):
            nic = self.interface(host, f'nic{n}', mode='access', untagged_vlan=vlan)
            self.cable(nic, self.interface(self.switch, f'ether2{n}', mode='access', untagged_vlan=vlan))
            IPAddress.objects.create(address=f'192.0.{vlan.vid}.12/24', assigned_object=nic)
        initiator = Initiator.objects.create(iqn='iqn.1993-08.org.example:host2', device=host)
        initiator.luns.add(self.lun)
        return host

    def test_switch_and_array(self):
        self.assertEqual(self.impact(self.switch), [('lost', [0], ['vm'])])
        self.assertEqual(self.impact(self.array), [('lost', [0], ['vm'])])

    def test_one_of_two_switches(self):
        other = Device.objects.create(name='switch2', **self.device_kwargs)
        for port in (self.host_ports[1], self.array_ports[1]):
            Interface.objects.filter(pk=port.pk).update(device=other)
        self.assertEqual(self.impact(other), [('degraded', [1], [])])

    def test_one_of_two_hosts(self):
        self.add_host()
        self.assertEqual(self.impact(self.host), [('partial', [0, 2], [])])
        VirtualMachine.objects.filter(pk=self.vm.pk).update(device=self.host)
        self.assertEqual(self.impact(self.host), [('partial', [0, 2], ['vm'])])

    def test_undocumented_paths(self):
        Portal.objects.all().delete()
        self.assertEqual(self.impact(self.switch), [('unknown', [None], [])])
        self.assertEqual(self.impact(self.array), [('lost', [0], ['vm'])])
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse('dcim:device_iscsi_impact', args=[self.switch.pk]), headers={'accept-language': 'en'},
        )
        self.assertContains(response, 'Effect unknown')
        self.assertNotContains(response, 'No effect')

    def test_unrelated_device(self):
        other = Device.objects.create(name='other', **self.device_kwargs)
        self.assertFalse(related_luns(other).exists())
        self.assertEqual(self.impact(other), [])

    def test_tab(self):
        self.client.force_login(self.admin)
        for device in (self.host, self.switch, self.array):
            url = reverse('dcim:device_iscsi_impact', args=[device.pk])
            self.assertContains(self.client.get(url), 'lun0')
            self.assertContains(self.client.get(device.get_absolute_url()), url)
        other = Device.objects.create(name='other', **self.device_kwargs)
        self.assertNotContains(self.client.get(other.get_absolute_url()), 'iscsi-impact')


class ImportTest(PluginTestCase):
    def load(self, name, data):
        self.client.force_login(self.admin)
        before = MODELS[name].objects.count()
        response = self.client.post(reverse(f'plugins:netbox_iscsi:{name}_bulk_import'), {
            'data': data, 'format': 'csv', 'csv_delimiter': ',',
        })
        self.assertEqual(MODELS[name].objects.count(), before + 1, response.content.decode()[-3000:] if response.content else '')

    def test_csv(self):
        IPAddress.objects.create(address='192.0.20.2/24', assigned_object=self.array.interfaces.first())
        self.load('target', 'name,iqn,device\nt2,iqn.2005-10.org.example:t2,array')
        self.load('portal', 'target,ip_address,port\nt2,192.0.20.2/24,3260')
        Portal.objects.filter(target__name='t2').delete()
        self.load('portal', 'target,ip_address\nt2,192.0.20.2/24')
        self.assertEqual(Portal.objects.get(target__name='t2').port, 3260)
        self.load('lun', 'target,name,number,size\nt2,lun5,5,2048')
        self.load('initiator', 'iqn,virtual_machine,luns\niqn.1993-08.org.example:vm,vm,"lun0,lun5"')
        self.load('datastore', 'name,type,cluster,lun\nstore2,vmfs,cluster,lun5')
        self.assertEqual(Initiator.objects.get(virtual_machine=self.vm).luns.count(), 2)


class ValidationTest(PluginTestCase):
    def test_host_required_and_single(self):
        for hosts in ({}, {'device': self.host, 'virtual_machine': self.vm}):
            with self.assertRaises(ValidationError):
                Target(name='x', iqn='iqn.2005-10.org.example:x', **hosts).full_clean()

    def test_iqn(self):
        with self.assertRaises(ValidationError):
            Target(name='x', iqn='pve-lun0', device=self.array).full_clean()

    def test_portal_address_of_another_host(self):
        ip = IPAddress.objects.get(address='192.0.20.11/24')
        with self.assertRaises(ValidationError):
            Portal(target=self.target, ip_address=ip).full_clean()

    def test_disk_on_one_datastore(self):
        other = Datastore.objects.create(name='other')
        with self.assertRaises(ValidationError):
            other.check_disks([self.disk])
        self.datastore.check_disks([self.disk])

    def test_disk_follows_proxmox_storage(self):
        cluster = self.vm.cluster_id
        fast = Datastore.objects.create(name='fast', cluster=self.vm.cluster, proxmox_storage='fast')
        move_disk(self.disk, cluster, 'fast')
        self.assertEqual([*self.disk.iscsi_datastores.all()], [fast])
        # Same storage name on another cluster, or a storage that no datastore follows
        move_disk(self.disk, cluster, 'local')
        self.assertFalse(self.disk.iscsi_datastores.exists())
        move_disk(self.disk, None, 'fast')
        self.assertFalse(self.disk.iscsi_datastores.exists())

    def test_datastore_filled_by_hand_is_kept(self):
        move_disk(self.disk, self.vm.cluster_id, 'local')
        self.assertEqual([*self.disk.iscsi_datastores.all()], [self.datastore])

    def test_proxmox_storage_validation(self):
        with self.assertRaises(ValidationError):
            Datastore(name='x', type='lvm', proxmox_storage='fast').full_clean()
        Datastore.objects.create(name='fast', cluster=self.vm.cluster, proxmox_storage='fast')
        with self.assertRaises(ValidationError):
            Datastore(name='x', type='lvm', cluster=self.vm.cluster, proxmox_storage='fast').full_clean()


@skipUnless(apps.is_installed('netbox_proxbox'), 'needs netbox-proxbox')
class ProxboxTest(PluginTestCase):
    def setUp(self):
        self.client.force_login(self.admin)
        storage = apps.get_model('netbox_proxbox', 'ProxmoxStorage')
        self.fast, self.local = (storage.objects.create(cluster=self.vm.cluster, name=n) for n in ('fast', 'local'))
        self.state = apps.get_model('netbox_proxbox', 'ProxboxVirtualDiskSyncState')(virtual_disk=self.disk)

    def set_storage(self, storage):
        self.state.proxbox_storage = storage
        self.state.save()

    def test_disk_table_shows_a_local_storage(self):
        self.set_storage(self.local)
        self.admin.config.set('tables.VirtualMachineVirtualDiskTable.columns', ['iscsi_proxmox_storage'], commit=True)
        response = self.client.get(reverse('virtualization:virtualmachine_disks', args=[self.vm.pk]))
        self.assertContains(response, '>local<')

    def test_synchronization_moves_the_disk(self):
        fast = Datastore.objects.create(name='fast', cluster=self.vm.cluster, proxmox_storage='fast')
        self.set_storage(self.fast)
        self.assertEqual([*self.disk.iscsi_datastores.all()], [fast])
        self.set_storage(self.local)
        self.assertFalse(self.disk.iscsi_datastores.exists())

    def test_form_fills_the_datastore(self):
        self.datastore.virtual_disks.clear()
        self.set_storage(self.fast)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('plugins:netbox_iscsi:datastore_add'), {
                'name': 'fast', 'type': 'lvm', 'cluster': self.vm.cluster_id, 'proxmox_storage': 'fast',
            })
        self.assertEqual([d.name for d in self.disk.iscsi_datastores.all()], ['fast'])


class PageTest(PluginTestCase):
    def setUp(self):
        self.client.force_login(self.admin)

    def test_storage_tab_of_a_hybrid_machine(self):
        VirtualDisk.objects.create(virtual_machine=self.vm, name='scsi-local', size=64)
        # The expected text is the English one, whatever the default language of the instance is
        self.client.cookies.load({settings.LANGUAGE_COOKIE_NAME: 'en'})
        response = self.client.get(reverse('virtualization:virtualmachine_iscsi_storage', args=[self.vm.pk]))
        self.assertContains(response, 'scsi-local')
        self.assertContains(response, 'Not on iSCSI', count=1)

    def test_disk_table_columns(self):
        columns = ['name', 'iscsi_datastore', 'iscsi_lun']
        for table in ('VirtualMachineVirtualDiskTable', 'VirtualDiskTable'):
            self.admin.config.set(f'tables.{table}.columns', columns, commit=True)
        for url in (
            reverse('virtualization:virtualmachine_disks', args=[self.vm.pk]),
            reverse('virtualization:virtualdisk_list'),
        ):
            response = self.client.get(url)
            self.assertContains(response, self.datastore.get_absolute_url())
            self.assertContains(response, self.lun.get_absolute_url())

    def test_pages(self):
        for name, model in MODELS.items():
            obj = model.objects.first()
            for view in ('list', 'add', 'bulk_import'):
                with self.subTest(model=name, view=view):
                    self.assertEqual(self.client.get(reverse(f'plugins:netbox_iscsi:{name}_{view}')).status_code, 200)
            for view in ('', '_edit', '_delete', '_changelog', '_journal'):
                with self.subTest(model=name, view=view):
                    url = reverse(f'plugins:netbox_iscsi:{name}{view}', args=[obj.pk])
                    # A LUN used by a datastore is protected: its delete page redirects back with an error
                    protected = view == '_delete' and name in ('target', 'lun')
                    self.assertEqual(self.client.get(url).status_code, 302 if protected else 200)

    def test_search_and_filters(self):
        for name in MODELS:
            url = reverse(f'plugins:netbox_iscsi:{name}_list')
            self.assertEqual(self.client.get(url, {'q': 'example'}).status_code, 200)

    def test_virtual_machine_tab(self):
        url = reverse('virtualization:virtualmachine_iscsi_storage', args=[self.vm.pk])
        self.assertContains(self.client.get(url), 'lun0')
        self.assertContains(self.client.get(self.vm.get_absolute_url()), url)

    def test_create_and_bulk_edit(self):
        self.client.post(reverse('plugins:netbox_iscsi:lun_add'), {'target': self.target.pk, 'name': 'lun1', 'number': 1})
        lun = LUN.objects.get(name='lun1')
        self.client.post(reverse('plugins:netbox_iscsi:lun_bulk_edit'), {'pk': [lun.pk], 'description': 'new', '_apply': 1})
        lun.refresh_from_db()
        self.assertEqual(lun.description, 'new')

    def test_form_refuses_disk_on_two_datastores(self):
        self.client.post(reverse('plugins:netbox_iscsi:datastore_add'), {
            'name': 'other', 'type': 'lvm', 'virtual_disks': [self.disk.pk],
        })
        self.assertFalse(Datastore.objects.filter(name='other').exists())

    def test_paths_need_permissions(self):
        user = User.objects.create_user(username='reader')
        permission = ObjectPermission.objects.create(name='luns', actions=['view'])
        permission.object_types.set([o for o in permission.object_types.model.objects.filter(app_label='netbox_iscsi', model='lun')])
        permission.users.add(user)
        self.client.force_login(user)
        response = self.client.get(self.lun.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'iscsi-paths')
        self.assertNotContains(response, 'nic0')


class APITest(PluginTestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.admin)

    def url(self, name, *args):
        return reverse(f'plugins-api:netbox_iscsi-api:{name}-{"detail" if args else "list"}', args=args)

    def test_read(self):
        for name, model in MODELS.items():
            with self.subTest(model=name):
                self.assertEqual(self.api.get(self.url(name)).json()['count'], model.objects.count())
                self.assertEqual(self.api.get(self.url(name, model.objects.first().pk)).status_code, 200)

    def test_write(self):
        response = self.api.post(self.url('lun'), {'target': self.target.pk, 'name': 'lun1', 'number': 1}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        response = self.api.post(self.url('initiator'), {
            'iqn': 'iqn.1993-08.org.example:vm', 'virtual_machine': self.vm.pk, 'luns': [response.json()['id']],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)

    def test_disk_on_two_datastores(self):
        response = self.api.post(self.url('datastore'), {'name': 'other', 'virtual_disks': [self.disk.pk]}, format='json')
        self.assertEqual(response.status_code, 400)
