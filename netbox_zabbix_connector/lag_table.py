"""Use the native connection column for member cables and show aggregate peers alongside them."""
from django.db.models import Exists, OuterRef, Prefetch
from django.template.loader import render_to_string
from dcim.models import Interface
from django.utils.html import format_html
from dcim.tables import DeviceInterfaceTable as NativeDeviceInterfaceTable
from dcim.views import DeviceInterfacesView
from .models import LogicalConnection
from .interface_connections import InterfaceConnectionTable


# NetBox keys preferences by class name. Declaring a 'name' property here
# would remove the inherited name column during django-tables2 class creation.
class DeviceInterfaceTable(NativeDeviceInterfaceTable):
    class Meta(NativeDeviceInterfaceTable.Meta):
        default_columns = tuple(dict.fromkeys((
            *NativeDeviceInterfaceTable.Meta.default_columns, 'untagged_vlan', 'tagged_vlans',
        )))

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.columns['connection'].column.empty_values = ()

    def render_connection(self,record,value,column,bound_column,bound_row):
        peer = InterfaceConnectionTable.peer(record)
        action = ''
        if getattr(record,'type',None) == 'lag' and getattr(record,'can_edit_lag',False):
            links = list(record.virtual_outgoing) + list(record.virtual_incoming)
            action = render_to_string('netbox_zabbix_connector/buttons/lag.html', {
                'lag_port':record,'lag_link':links[0] if links else None,'compact':True})
        if peer:
            return format_html('<a href="{}">{}</a> › <a href="{}">{}</a> <small>LAG</small> {}',
                               peer.device.get_absolute_url(),peer.device,peer.get_absolute_url(),peer,action)
        if not value:
            return action or self.default
        return column.render(record=record, value=value, table=self, bound_column=bound_column, bound_row=bound_row)

    def value_connection(self,record,value):
        peer = InterfaceConnectionTable.peer(record)
        return super().value_connection([peer] if peer else value)


class LagInterfacesView(DeviceInterfacesView):
    table = DeviceInterfaceTable

    def get_children(self,request,parent):
        links = LogicalConnection.objects.active().visible_to(request.user).filter(interface_a__type='lag',interface_b__type='lag')
        editable = Interface.objects.restrict(request.user,'change').filter(pk=OuterRef('pk'),type='lag')
        return super().get_children(request,parent).annotate(can_edit_lag=Exists(editable)).prefetch_related(
            Prefetch('zbx_virtual_a',queryset=links.select_related('interface_b__device'),to_attr='virtual_outgoing'),
            Prefetch('zbx_virtual_b',queryset=links.select_related('interface_a__device'),to_attr='virtual_incoming'))
