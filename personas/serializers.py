from django.db import transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.fields import StrictBooleanField
from core.serializers import StrictModelSerializer, StrictSerializer

from .models import Departamento, Direccion, Localidad, Persona, PersonaEP, Provincia, TipoVinculo, Vinculo


def _actualizar_direccion(direccion, datos):
    if direccion is None:
        return Direccion.objects.create(**datos)
    for campo, valor in datos.items():
        setattr(direccion, campo, valor)
    direccion.save()
    return direccion


class PersonaSerializer(StrictModelSerializer):
    activo = StrictBooleanField(required=False)

    class Meta:
        model = Persona
        fields = (
            'id_persona',
            'nombre',
            'apellido',
            'telefono',
            'email',
            'direccion',
            'activo',
            'sexo',
            'fecha_nacimiento',
        )
        extra_kwargs = {
            'direccion': {'allow_null': True, 'required': False},
            'email': {'required': False, 'allow_null': True, 'allow_blank': False},
        }


class DireccionSerializer(StrictModelSerializer):
    class Meta:
        model = Direccion
        fields = ('id_direccion', 'calle', 'departamento', 'numero', 'piso', 'localidad')
        extra_kwargs = {
            'calle': {'required': True, 'allow_null': False, 'allow_blank': False},
            'numero': {'required': True, 'allow_null': False},
            'localidad': {'allow_null': True, 'required': False},
            'departamento': {'allow_null': True, 'required': False},
            'piso': {'allow_null': True, 'required': False},
        }


class ReferenteSerializer(StrictModelSerializer):
    direccion = DireccionSerializer(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Persona
        fields = ('nombre', 'apellido', 'telefono', 'email', 'sexo', 'fecha_nacimiento', 'direccion')
        extra_kwargs = {
            'email': {'required': False, 'allow_null': True, 'allow_blank': False},
            'sexo': {'required': False, 'allow_null': True},
            'fecha_nacimiento': {'required': False, 'allow_null': True},
        }


class VinculoAnidadoSerializer(StrictModelSerializer):
    class Meta:
        model = Vinculo
        fields = ('id_vinculo', 'persona', 'tipo_vinculo', 'orden_contacto')
        extra_kwargs = {'orden_contacto': {'read_only': True}}


class VinculoOrdenSerializer(StrictSerializer):
    prioritarios = serializers.ListField(child=serializers.IntegerField(min_value=1), allow_empty=True)

    def validate_prioritarios(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError('La lista de vínculos prioritarios no puede repetir IDs.')
        return value


class PersonaEPSerializer(StrictModelSerializer):
    direccion = DireccionSerializer(write_only=True, required=False, allow_null=True)
    referente = ReferenteSerializer(write_only=True)
    vinculos = serializers.SerializerMethodField()
    direccion_id = serializers.IntegerField(read_only=True)
    referente_id = serializers.IntegerField(read_only=True)
    activo = StrictBooleanField(required=False)
    activa_taller = StrictBooleanField(required=False)
    escolaridad_completa = StrictBooleanField(required=False)
    tiene_acompanante = StrictBooleanField(required=False)
    tiene_cuidador = StrictBooleanField(required=False)
    vive_solo = StrictBooleanField(required=False)

    class Meta:
        model = PersonaEP
        fields = (
            'id_persona',
            'nombre',
            'apellido',
            'telefono',
            'email',
            'direccion_id',
            'activo',
            'sexo',
            'fecha_nacimiento',
            'activa_taller',
            'escolaridad_completa',
            'fecha_ingreso',
            'maxima_escolaridad_alcanzada',
            'tiene_acompanante',
            'tiene_cuidador',
            'vive_solo',
            'ocupacion_previa',
            'ocupacion_actual',
            'referente_id',
            'direccion',
            'referente',
            'vinculos',
        )
        extra_kwargs = {
            'email': {'required': False, 'allow_null': True, 'allow_blank': False},
            'sexo': {'required': False, 'allow_null': True},
            'fecha_nacimiento': {'required': False, 'allow_null': True},
            'fecha_ingreso': {'required': False},
        }

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, PersonaEP):
            # Permite al UniqueValidator excluir el referente actual en actualizaciones anidadas.
            fields['referente'].instance = self.instance.referente
        return fields

    @extend_schema_field(VinculoAnidadoSerializer(many=True))
    def get_vinculos(self, obj):
        vinculos = getattr(obj, 'vinculos_ordenados', None)
        if vinculos is None:
            vinculos = Vinculo.objects.listar_por_orden_contacto(obj.pk)
        return VinculoAnidadoSerializer(vinculos, many=True).data

    def create(self, validated_data):
        with transaction.atomic():
            referente_data = validated_data.pop('referente')
            direccion_data = validated_data.pop('direccion', None)

            referente_direccion_data = referente_data.pop('direccion', None)
            referente_direccion = (
                Direccion.objects.create(**referente_direccion_data) if referente_direccion_data else None
            )
            referente = Persona.objects.create(
                **referente_data,
                activo=True,
                direccion=referente_direccion,
            )

            direccion = Direccion.objects.create(**direccion_data) if direccion_data else None

            validated_data['direccion'] = direccion
            validated_data['referente'] = referente
            validated_data['activo'] = True
            return super().create(validated_data)

    def update(self, instance, validated_data):
        with transaction.atomic():
            referente_data = validated_data.pop('referente', None)
            direccion_data = validated_data.pop('direccion', None)

            if referente_data is not None:
                referente = instance.referente
                referente_direccion_data = referente_data.pop('direccion', None)
                if referente_direccion_data is not None:
                    referente.direccion = _actualizar_direccion(referente.direccion, referente_direccion_data)
                for campo, valor in referente_data.items():
                    setattr(referente, campo, valor)
                referente.save()

            if direccion_data is not None:
                instance.direccion = _actualizar_direccion(instance.direccion, direccion_data)

            return super().update(instance, validated_data)


class LocalidadSerializer(StrictModelSerializer):
    class Meta:
        model = Localidad
        fields = ('id_localidad', 'nombre', 'codigo_postal', 'departamento')
        extra_kwargs = {'departamento': {'allow_null': True, 'required': False}}


class ProvinciaSerializer(StrictModelSerializer):
    class Meta:
        model = Provincia
        fields = ('id_provincia', 'nombre')


class DepartamentoSerializer(StrictModelSerializer):
    provincia_nombre = serializers.CharField(source='provincia.nombre', read_only=True, allow_null=True)

    class Meta:
        model = Departamento
        fields = ('id_departamento', 'nombre', 'provincia_nombre', 'provincia')
        extra_kwargs = {'provincia': {'allow_null': True, 'required': False}}

    def validate(self, attrs):
        if self.initial_data.get('provincia_nombre') is not None:
            raise serializers.ValidationError(
                {
                    'provincia_nombre': "El campo 'provincia_nombre' es de solo lectura en el contrato normalizado; use 'provincia' con el ID del catálogo /api/v1/provincias."
                }
            )
        return attrs


class TipoVinculoSerializer(StrictModelSerializer):
    class Meta:
        model = TipoVinculo
        fields = ('id_tipo_vinculo', 'nombre')


class VinculoSerializer(StrictModelSerializer):
    class Meta:
        model = Vinculo
        fields = ('id_vinculo', 'persona', 'persona_ep', 'tipo_vinculo', 'orden_contacto')
        extra_kwargs = {
            'tipo_vinculo': {'allow_null': False, 'required': True},
            'orden_contacto': {'read_only': True},
        }
