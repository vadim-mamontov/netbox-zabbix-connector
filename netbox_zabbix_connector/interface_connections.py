"""Extend only the native DCIM interface connections list, including HTMX and CSV."""
import django_tables2 as tables
from django.db.models import Prefetch, Q
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from django.utils.deprecation import MiddlewareMixin

from dcim.models import Interface
from dcim.tables import InterfaceConnectionTable as NativeConnections
from dcim.views import InterfaceConnectionsListView

from .models import LogicalConnection


class InterfaceConnectionTable(NativeConnections):
    connection_type = tables.Column(verbose_name=_('Type'), accessor='pk', orderable=False)
    connection = tables.Column(verbose_name=_('Connection'), accessor='pk', orderable=False)

    class Meta(NativeConnections.Meta):
        fields = ('device', 'interface', 'connection_type', 'connection', 'reachable')
        default_columns = fields

    @staticmethod
    def peer(record):
        for link in getattr(record, 'virtual_outgoing', ()):
            return link.interface_b
        for link in getattr(record, 'virtual_incoming', ()):
            return link.interface_a
        return None

    def render_connection_type(self, record):
        if self.peer(record) is not None:
            if getattr(record,'type',None) == 'lag':
                return _('Logical LAG')
            return _('Virtual')
        return _('Wireless') if record.wireless_link_id else _('Physical')

    def destinations(self, record):
        peer = self.peer(record)
        if peer is not None:
            return [peer]
        return record._path.destinations if record._path else []

    def render_connection(self, record):
        def endpoint(obj):
            parent = getattr(obj, 'parent_object', None)
            prefix = format_html('<a href="{}">{}</a> › ', parent.get_absolute_url(), parent) if parent else ''
            return format_html('{}<a href="{}">{}</a>', prefix, obj.get_absolute_url(), obj)
        return format_html_join(mark_safe('<br>'), '{}', ((endpoint(obj),) for obj in self.destinations(record)))

    def value_connection(self, record):
        return super().value_connection(self.destinations(record))


class VirtualConnectionsView(InterfaceConnectionsListView):
    table = InterfaceConnectionTable

    def get_queryset(self, request):
        if not request.user.has_perm('dcim.view_interface'):
            return super().get_queryset(request)
        links = LogicalConnection.objects.active().visible_to(request.user)
        return Interface.objects.filter(
            Q(_path__is_complete=True) | Q(pk__in=links.values('interface_a_id')) |
            Q(pk__in=links.values('interface_b_id'))
        ).prefetch_related(
            Prefetch('zbx_virtual_a', queryset=links.select_related('interface_b__device'), to_attr='virtual_outgoing'),
            Prefetch('zbx_virtual_b', queryset=links.select_related('interface_a__device'), to_attr='virtual_incoming'),
        )


class InterfaceConnectionsMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        if (request.method in ('GET', 'HEAD') and request.resolver_match
                and request.resolver_match.view_name == 'dcim:interface_connections_list'):
            return VirtualConnectionsView.as_view()(request, *view_args, **view_kwargs)
        if (request.method in ('GET','HEAD') and request.resolver_match
                and request.resolver_match.view_name == 'dcim:device_interfaces'):
            from .lag_table import LagInterfacesView
            return LagInterfacesView.as_view()(request,*view_args,**view_kwargs)
        if (request.method in ('GET','HEAD') and request.resolver_match
                and request.resolver_match.view_name == 'dcim:interface'):
            from .lag_detail import LagDetailView
            return LagDetailView.as_view()(request,*view_args,**view_kwargs)
        return None
