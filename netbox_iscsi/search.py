from netbox.search import SearchIndex

from .models import LUN, Datastore, Initiator, Target


class TargetIndex(SearchIndex):
    model = Target
    fields = (('name', 100), ('iqn', 110), ('description', 500), ('comments', 5000))
    display_attrs = ('device', 'virtual_machine', 'description')


class LUNIndex(SearchIndex):
    model = LUN
    fields = (('name', 100), ('wwid', 110), ('description', 500), ('comments', 5000))
    display_attrs = ('target', 'number', 'description')


class InitiatorIndex(SearchIndex):
    model = Initiator
    fields = (('iqn', 110), ('description', 500), ('comments', 5000))
    display_attrs = ('device', 'virtual_machine', 'description')


class DatastoreIndex(SearchIndex):
    model = Datastore
    fields = (('name', 100), ('description', 500), ('comments', 5000))
    display_attrs = ('type', 'cluster', 'lun', 'description')


indexes = [TargetIndex, LUNIndex, InitiatorIndex, DatastoreIndex]
