from netbox.api.routers import NetBoxRouter

from . import views

app_name = 'netbox_iscsi'

router = NetBoxRouter()
router.register('targets', views.TargetViewSet)
router.register('portals', views.PortalViewSet)
router.register('luns', views.LUNViewSet)
router.register('initiators', views.InitiatorViewSet)
router.register('datastores', views.DatastoreViewSet)

urlpatterns = router.urls
