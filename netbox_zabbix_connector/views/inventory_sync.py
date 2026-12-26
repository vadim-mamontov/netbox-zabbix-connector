from django.utils.translation import gettext_lazy as _
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from netbox_zabbix_connector.forms.inventory_sync import InventorySyncSettingsForm
from netbox_zabbix_connector.models import ZabbixInventorySyncSettings


class InventorySyncSettingsView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = 'netbox_zabbix_connector.view_zabbixserver'
    template_name = 'netbox_zabbix_connector/inventory_sync_settings.html'

    def get(self, request):
        settings = ZabbixInventorySyncSettings.load()
        return render(request, self.template_name, {'form': InventorySyncSettingsForm(instance=settings, user=request.user), 'settings': settings})

    def post(self, request):
        settings = ZabbixInventorySyncSettings.load()
        form = InventorySyncSettingsForm(request.POST, instance=settings, user=request.user)
        if form.is_valid():
            fields = [name for name in form.fields if form.can_manage or 'icmp' not in name]
            form.save(commit=False).save(update_fields=fields)
            messages.success(request, _('Zabbix inventory sync settings saved.'))
            return redirect('plugins:netbox_zabbix_connector:inventory_sync_settings')
        return render(request, self.template_name, {'form': form, 'settings': settings})
