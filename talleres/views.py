from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.exceptions import NotFound
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.exceptions import ValidationError
from core.mixins import CascadeFilterMixin, ModelPKMixin, NoPaginationMixin, auto_tag_schema_view
from core.permission import AdminOrReadOnly
from core.schema import error_response

from . import services
from .managers import CAMPOS_ORDEN_ENCUENTRO
from .models import (
    Actividad,
    AsistenciaEncuentro,
    Encuentro,
    EncuentroFactorGlobal,
    EncuentroTaller,
    EncuentroTallerActividad,
    FactorGlobal,
    Taller,
    UnidadObservacion,
    ValorVariableUO,
    VariableUO,
)
from .serializers import (
    ActividadSerializer,
    AsistenciaEncuentroSerializer,
    EncuentroFactorGlobalSerializer,
    EncuentroSerializer,
    EncuentroTallerActividadSerializer,
    EncuentroTallerSerializer,
    FactorGlobalSerializer,
    ReporteFaltasConsecutivasSerializer,
    RosterAsistenciaSerializer,
    TallerSerializer,
    UnidadObservacionSerializer,
    ValorVariableUOSerializer,
    VariableUOSerializer,
)

VALORES_ORDERING = {campo: (campo, False) for campo in CAMPOS_ORDEN_ENCUENTRO}
VALORES_ORDERING |= {f'-{campo}': (campo, True) for campo in CAMPOS_ORDEN_ENCUENTRO}


def _valor_ordering(request):
    """Traduce `?ordering` a (campo, descendente); `None` si está ausente o no hay request."""
    if request is None or 'ordering' not in request.query_params:
        return None
    valor = request.query_params.get('ordering')
    orden = VALORES_ORDERING.get(valor)
    if orden is None:
        opciones = ', '.join(VALORES_ORDERING)
        raise ValidationError({'detail': f'El parámetro "ordering" debe ser uno de: {opciones} (recibido: "{valor}").'})
    return orden


@auto_tag_schema_view
class TallerViewSet(ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = Taller.objects
    serializer_class = TallerSerializer
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            204: OpenApiResponse(description='Sin contenido'),
            409: error_response(409, 'No se puede eliminar un taller con encuentros o actividades asociados'),
        },
    )
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.validar_borrado()
        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)


@auto_tag_schema_view
@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='ordering',
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                enum=list(VALORES_ORDERING),
                description=(
                    'Ordena encuentros por fecha; el prefijo "-" invierte la dirección. '
                    'Desempata por PK ascendente. Sin el parámetro se conserva el orden por PK.'
                ),
            ),
        ],
    ),
)
class EncuentroViewSet(ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = Encuentro.objects
    serializer_class = EncuentroSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        orden = _valor_ordering(getattr(self, 'request', None))
        if orden is not None:
            campo, descendente = orden
            qs = self.manager.ordenar_por(campo, descendente, qs)
        return qs.prefetch_related('talleres__actividades_realizadas')


@auto_tag_schema_view
@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='encuentro',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filtra encuentros-talleres por encuentro (FK encuentro). Con filtro activo la respuesta es array plano.',
            ),
        ],
    ),
)
class EncuentroTallerViewSet(CascadeFilterMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = EncuentroTaller.objects
    serializer_class = EncuentroTallerSerializer
    permission_classes = [IsAuthenticated]
    cascade_lookups = {'encuentro': 'encuentro'}

    def get_queryset(self):
        return super().get_queryset().prefetch_related('actividades_realizadas')


@auto_tag_schema_view
class ActividadViewSet(ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = Actividad.objects
    serializer_class = ActividadSerializer
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            204: OpenApiResponse(description='Sin contenido'),
            409: error_response(409, 'No se puede eliminar una actividad con registros de actividades realizadas'),
        },
    )
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.validar_borrado()
        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)


@auto_tag_schema_view
@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='encuentro',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    'Filtra encuentros-talleres-actividades por encuentro '
                    '(FK encuentro_taller → encuentro). Con filtro activo la respuesta es array plano.'
                ),
            ),
        ],
    ),
)
class EncuentroTallerActividadViewSet(CascadeFilterMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = EncuentroTallerActividad.objects
    serializer_class = EncuentroTallerActividadSerializer
    permission_classes = [IsAuthenticated]
    cascade_lookups = {'encuentro': 'encuentro_taller__encuentro'}

    @extend_schema(
        responses={
            204: OpenApiResponse(description='Sin contenido'),
            409: error_response(
                409, 'No se puede eliminar una actividad realizada con valores de variable UO asociados'
            ),
        },
    )
    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.validar_borrado()
        self.perform_destroy(instance)
        return Response(status=status.HTTP_204_NO_CONTENT)


@auto_tag_schema_view
@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='encuentro',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filtra asistencias de encuentro por encuentro (FK encuentro). Con filtro activo la respuesta es array plano.',
            ),
        ],
    ),
    update=extend_schema(
        responses={
            200: AsistenciaEncuentroSerializer,
            409: error_response(409, 'El par persona_ep + encuentro ya está ocupado por otra asistencia'),
        },
    ),
    partial_update=extend_schema(
        responses={
            200: AsistenciaEncuentroSerializer,
            409: error_response(409, 'El par persona_ep + encuentro ya está ocupado por otra asistencia'),
        },
    ),
)
class AsistenciaEncuentroViewSet(CascadeFilterMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = AsistenciaEncuentro.objects
    serializer_class = AsistenciaEncuentroSerializer
    permission_classes = [IsAuthenticated]
    cascade_lookups = {'encuentro': 'encuentro'}

    @extend_schema(
        summary='Registrar asistencia de encuentro',
        description=(
            'Upsert sobre el par `persona_ep` + `encuentro`: si no existe la asistencia se crea (201); '
            'si ya existe se actualiza únicamente `estado`, se conserva la fila y se responde 200.'
        ),
        responses={
            201: AsistenciaEncuentroSerializer,
            200: AsistenciaEncuentroSerializer,
            400: error_response(400, 'Datos inválidos'),
        },
    )
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        asistencia, creada = self.manager.registrar_asistencia(datos['persona_ep'], datos['encuentro'], datos['estado'])
        salida = self.get_serializer(asistencia)
        codigo = status.HTTP_201_CREATED if creada else status.HTTP_200_OK
        return Response(salida.data, status=codigo)

    def perform_update(self, serializer):
        actual = serializer.instance
        actual.validar_disponibilidad(
            serializer.validated_data.get('persona_ep', actual.persona_ep),
            serializer.validated_data.get('encuentro', actual.encuentro),
        )
        serializer.save()


@extend_schema(
    tags=['talleres'],
    description=(
        'Roster del encuentro con una fila por persona activa. `justificada` es true solo para el estado '
        '"Ausente" cuando un evento de la persona cubre la fecha o el encuentro tiene al menos un factor global asociado.'
    ),
    responses={
        200: RosterAsistenciaSerializer(many=True),
        400: error_response(400, 'Identificador de encuentro no numérico'),
        404: error_response(404, 'Encuentro no encontrado'),
    },
)
class RosterEncuentroAsistenciasView(NoPaginationMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RosterAsistenciaSerializer
    queryset = AsistenciaEncuentro.objects.none()

    def get(self, request, encuentro_pk):
        try:
            encuentro_id = int(encuentro_pk)
        except (TypeError, ValueError):
            raise ValidationError('El identificador del encuentro debe ser numérico') from None
        encuentro = Encuentro.objects.filter(pk=encuentro_id).first()
        if encuentro is None:
            raise NotFound('No encontrado')
        return Response(self.get_serializer(services.listar_roster(encuentro), many=True).data)


@extend_schema(
    tags=['talleres'],
    description=(
        'Pacientes activos con ausencia injustificada —no cubierta por un evento personal ni por un factor global— '
        'en los últimos tres encuentros que registran asistencias. '
        'Devuelve un array plano con el detalle de los tres encuentros evaluados.'
    ),
    responses={
        200: ReporteFaltasConsecutivasSerializer(many=True),
        401: error_response(401, 'No autenticado'),
        403: error_response(403, 'Permiso denegado'),
    },
)
class ReporteFaltasConsecutivasView(NoPaginationMixin, GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReporteFaltasConsecutivasSerializer
    queryset = AsistenciaEncuentro.objects.none()

    def get(self, request):
        datos = services.listar_faltas_consecutivas()
        return Response(self.get_serializer(datos, many=True).data)


@auto_tag_schema_view
@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='encuentro',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filtra encuentros-factores-globales por encuentro (FK encuentro). Con filtro activo la respuesta es array plano.',
            ),
        ],
    ),
)
class EncuentroFactorGlobalViewSet(CascadeFilterMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = EncuentroFactorGlobal.objects
    serializer_class = EncuentroFactorGlobalSerializer
    permission_classes = [IsAuthenticated]
    cascade_lookups = {'encuentro': 'encuentro'}


@auto_tag_schema_view
class FactorGlobalViewSet(NoPaginationMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = FactorGlobal.objects
    serializer_class = FactorGlobalSerializer
    permission_classes = [AdminOrReadOnly]


@auto_tag_schema_view
class UnidadObservacionViewSet(NoPaginationMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = UnidadObservacion.objects
    serializer_class = UnidadObservacionSerializer
    permission_classes = [IsAuthenticated]


@auto_tag_schema_view
class VariableUOViewSet(NoPaginationMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = VariableUO.objects
    serializer_class = VariableUOSerializer
    permission_classes = [IsAuthenticated]


@auto_tag_schema_view
@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                name='asistencia_encuentro',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filtra valores de variable UO por asistencia de encuentro (FK asistencia_encuentro). Con filtro activo la respuesta es array plano.',
            ),
            OpenApiParameter(
                name='encuentro_taller_actividad',
                type=int,
                location=OpenApiParameter.QUERY,
                required=False,
                description='Filtra valores de variable UO por encuentro-taller-actividad (FK encuentro_taller_actividad). Con filtro activo la respuesta es array plano.',
            ),
        ],
    ),
)
class ValorVariableUOViewSet(CascadeFilterMixin, ModelPKMixin, viewsets.ModelViewSet):
    app_tag = 'talleres'
    manager = ValorVariableUO.objects
    serializer_class = ValorVariableUOSerializer
    permission_classes = [IsAuthenticated]
    cascade_lookups = {
        'asistencia_encuentro': 'asistencia_encuentro',
        'encuentro_taller_actividad': 'encuentro_taller_actividad',
    }
