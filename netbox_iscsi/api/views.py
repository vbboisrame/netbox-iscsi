from netbox.api.viewsets import NetBoxModelViewSet

from .. import filtersets, models
from . import serializers


class TargetViewSet(NetBoxModelViewSet):
    queryset = models.Target.objects.all()
    serializer_class = serializers.TargetSerializer
    filterset_class = filtersets.TargetFilterSet


class PortalViewSet(NetBoxModelViewSet):
    queryset = models.Portal.objects.all()
    serializer_class = serializers.PortalSerializer
    filterset_class = filtersets.PortalFilterSet


class LUNViewSet(NetBoxModelViewSet):
    queryset = models.LUN.objects.all()
    serializer_class = serializers.LUNSerializer
    filterset_class = filtersets.LUNFilterSet


class InitiatorViewSet(NetBoxModelViewSet):
    queryset = models.Initiator.objects.all()
    serializer_class = serializers.InitiatorSerializer
    filterset_class = filtersets.InitiatorFilterSet


class DatastoreViewSet(NetBoxModelViewSet):
    queryset = models.Datastore.objects.all()
    serializer_class = serializers.DatastoreSerializer
    filterset_class = filtersets.DatastoreFilterSet
