from django.db import transaction

from core.exceptions import ValidationError

from .models import PersonaEP, Vinculo


def reordenar_vinculos(persona_ep_pk, ids_vinculo):
    """Ordena los vínculos de contactos activos y quita el orden a los inactivos."""
    with transaction.atomic():
        persona_ep = PersonaEP.objects.select_for_update().get(pk=persona_ep_pk)
        vinculos = list(
            Vinculo.objects.select_for_update().select_related('persona').filter(persona_ep=persona_ep)
        )
        ids_paciente = {vinculo.pk for vinculo in vinculos}
        ids_visibles = {vinculo.pk for vinculo in vinculos if vinculo.persona.activo}
        if len(ids_vinculo) != len(ids_visibles) or set(ids_vinculo) != ids_visibles:
            raise ValidationError(
                {
                    'vinculos': [
                        f'La secuencia debe incluir exactamente los {len(ids_visibles)} '
                        'vínculos de personas activas del paciente.'
                    ]
                }
            )
        Vinculo.objects.filter(pk__in=ids_paciente).update(orden_contacto=None)
        for posicion, id_vinculo in enumerate(ids_vinculo, start=1):
            Vinculo.objects.filter(pk=id_vinculo).update(orden_contacto=posicion)
