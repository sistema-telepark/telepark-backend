from django.db import transaction

from core.exceptions import ValidationError

from .models import PersonaEP, Vinculo


def reordenar_vinculos(persona_ep_pk, ids_prioritarios):
    """Asigna posiciones a los vínculos priorizados y deja los demás sin orden."""
    with transaction.atomic():
        persona_ep = PersonaEP.objects.select_for_update().get(pk=persona_ep_pk)
        vinculos = list(
            Vinculo.objects.select_for_update().select_related('persona').filter(persona_ep=persona_ep)
        )
        ids_paciente = {vinculo.pk for vinculo in vinculos}
        ids_visibles = {vinculo.pk for vinculo in vinculos if vinculo.persona.activo}
        ids_prioritarios_set = set(ids_prioritarios)
        if len(ids_prioritarios) != len(ids_prioritarios_set):
            raise ValidationError(
                {'prioritarios': ['La lista de vínculos prioritarios no puede contener IDs repetidos.']}
            )
        if not ids_prioritarios_set.issubset(ids_visibles):
            raise ValidationError(
                {'prioritarios': ['Solo se pueden priorizar vínculos de personas activas asociados a este paciente.']}
            )

        Vinculo.objects.filter(pk__in=ids_paciente).update(orden_contacto=None)
        for posicion, id_vinculo in enumerate(ids_prioritarios, start=1):
            Vinculo.objects.filter(pk=id_vinculo).update(orden_contacto=posicion)
