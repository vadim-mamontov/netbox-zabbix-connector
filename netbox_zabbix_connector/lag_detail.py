"""Keep NetBox's native interface view and extend its extra_controls block."""
from dcim.models import Interface
from dcim.views import InterfaceView
from .models import LogicalConnection


class LagDetailView(InterfaceView):
    template_name = 'netbox_zabbix_connector/lag_detail.html'

    def get_extra_context(self, request, instance):
        context = super().get_extra_context(request, instance) or {}
        if instance.type != 'lag':
            return context
        link = LogicalConnection.objects.active().visible_to(request.user).for_interfaces([instance.pk]).first()
        peer = (link.interface_b if link.interface_a_id == instance.pk else link.interface_a) if link else None
        context.update(lag_port=instance, lag_link=link, lag_peer=peer,
                       can_edit_lag=Interface.objects.restrict(request.user,'change').filter(pk=instance.pk).exists())
        return context
