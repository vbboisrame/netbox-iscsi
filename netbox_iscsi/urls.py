from django.urls import include, path

from utilities.urls import get_model_urls

from . import views  # noqa: F401 (registers the views)

urlpatterns = []
for name, route in (
    ('target', 'targets'), ('portal', 'portals'), ('lun', 'luns'), ('initiator', 'initiators'),
    ('datastore', 'datastores'),
):
    urlpatterns += [
        path(f'{route}/', include(get_model_urls('netbox_iscsi', name, detail=False))),
        path(f'{route}/<int:pk>/', include(get_model_urls('netbox_iscsi', name))),
    ]
