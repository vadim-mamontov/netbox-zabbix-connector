from django.utils.translation import gettext_lazy as _
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models

from netbox.models import NetBoxModel

from netbox_zabbix_connector.constants.assignment_models import ASSIGNMENT_MODELS

__all__ = ('ZabbixTemplateAssignment',)


class ZabbixTemplateAssignment(NetBoxModel):
    zabbixtemplate = models.ForeignKey(to='netbox_zabbix_connector.ZabbixTemplate', on_delete=models.CASCADE, related_name='zabbixtemplateassignment')
    assigned_object_type = models.ForeignKey(to=ContentType, limit_choices_to=ASSIGNMENT_MODELS, on_delete=models.CASCADE, related_name='+', blank=True, null=True)
    assigned_object_id = models.PositiveBigIntegerField(blank=True, null=True)
    assigned_object = GenericForeignKey(ct_field='assigned_object_type', fk_field='assigned_object_id')
    zabbixconfigurationgroup = models.ForeignKey('netbox_zabbix_connector.ZabbixConfigurationGroup', on_delete=models.SET_NULL, blank=True, null=True)

    prerequisite_models = ('netbox_zabbix_connector.ZabbixTemplate',)

    class Meta:
        verbose_name = _('Zabbix Template Assignment')
        verbose_name_plural = _('Zabbix Template Assignments')
        ordering = ('-created',)

        constraints = [
            models.UniqueConstraint(
                fields=['zabbixtemplate', 'assigned_object_type', 'assigned_object_id'],
                name='%(app_label)s_%(class)s_unique__templateassignment_per_object',
                violation_error_message='Template can only be assigned once to a given object',
            )
        ]

    def clean(self):
        if self.assigned_object_type is None or self.assigned_object_id is None:
            raise ValidationError('An assigned object must be provided')
        super().clean()

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)

    def __str__(self):
        ret_val = ''
        if self.assigned_object:
            ret_val = f'{str(self.assigned_object)} - {str(self.zabbixtemplate)}'

        return ret_val
