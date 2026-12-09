from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from rest_framework import status
from apps.accounts.models import Usuario
from django.contrib.auth.models import Group
import mimetypes

from django.http import FileResponse
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from api.serializers.accounts import (
    CompletarPerfilSerializer,
    EstablecerPasswordSerializer,
    FotoPerfilSerializer,
    PerfilPropioSerializer,
    UsuarioPublicoSerializer,
    UsuarioSerializer,
)
from core.permissions import EsAdministradorOElMismoUsuario, IsAdministrador

# Acciones sobre el propio perfil: cualquier usuario autenticado.
ACCIONES_PERFIL_PROPIO = {"me", "completar_perfil", "establecer_password", "foto"}


class UsuarioViewSet(ModelViewSet):
    queryset = Usuario.objects.all().order_by('id_usuario')
    serializer_class = UsuarioSerializer

    def get_permissions(self):
        """Gestionar usuarios es solo del Administrador (matriz de permisos).

        Excepciones: el propio perfil (me, completar_perfil) y el detalle
        propio. Cualquier otra acción, incluida una nueva, exige Administrador.
        """
        if self.action in ACCIONES_PERFIL_PROPIO:
            return [IsAuthenticated()]
        if self.action == "retrieve":
            return [IsAuthenticated(), EsAdministradorOElMismoUsuario()]
        return [IsAuthenticated(), IsAdministrador()]

    def get_serializer_class(self):
        # El listado nunca expone CI, celular ni fecha de nacimiento.
        if self.action == "list":
            return UsuarioPublicoSerializer
        # El propio usuario solo edita sus datos personales.
        if self.action == "me":
            return PerfilPropioSerializer
        return UsuarioSerializer

    def _block_self_deactivation(self, request, instance):
        """Un administrador no puede desactivar su propia cuenta."""
        if instance.pk == request.user.pk:
            activo = request.data.get('activo')
            if activo is not None and not activo:
                raise PermissionDenied("No puedes desactivar tu propia cuenta.")

    def update(self, request, *args, **kwargs):
        self._block_self_deactivation(request, self.get_object())
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        self._block_self_deactivation(request, self.get_object())
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.pk == request.user.pk:
            raise PermissionDenied("No puedes eliminar tu propia cuenta.")
        return super().destroy(request, *args, **kwargs)

    @action(detail=False, methods=['get', 'patch'], url_path='me')
    def me(self, request):
        """
        Retorna o actualiza el perfil del usuario autenticado.
        """
        if request.method == 'PATCH':
            serializer = self.get_serializer(request.user, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(serializer.data)
        
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)

    @action(detail=False, methods=['patch'], url_path='me/completar_perfil')
    def completar_perfil(self, request):
        """
        Endpoint dedicado para el onboarding de nuevos usuarios (especialmente OAuth).
        Valida CI, celular y apellido paterno.
        """
        serializer = CompletarPerfilSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        
        # Devolvemos el usuario completo tras la actualización
        full_serializer = UsuarioSerializer(request.user)
        return Response(full_serializer.data)

    @action(detail=False, methods=['post'], url_path='me/establecer_password')
    def establecer_password(self, request):
        """Primera contraseña de una cuenta creada solo con Google.

        Quien ya tiene contraseña la cambia en /auth/password/change/ pidiendo
        la actual. El cambio queda en la bitácora por la señal de Usuario.
        """
        serializer = EstablecerPasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['password1'])
        request.user.save()
        return Response({'detail': 'Contraseña creada. Ya puedes iniciar sesión con tu correo.'})

    @action(
        detail=False,
        methods=['get', 'post', 'delete'],
        url_path='me/foto',
        parser_classes=[MultiPartParser, FormParser, JSONParser],
    )
    def foto(self, request):
        """Foto de perfil del usuario autenticado (ver, subir o quitar)."""
        usuario = request.user
        if request.method == 'GET':
            if not usuario.foto_perfil:
                return Response({'detail': 'Sin foto de perfil.'}, status=status.HTTP_404_NOT_FOUND)
            try:
                archivo = usuario.foto_perfil.open('rb')
            except FileNotFoundError:
                return Response({'detail': 'Sin foto de perfil.'}, status=status.HTTP_404_NOT_FOUND)
            tipo = mimetypes.guess_type(usuario.foto_perfil.name)[0] or 'application/octet-stream'
            return FileResponse(archivo, content_type=tipo)

        if request.method == 'DELETE':
            if usuario.foto_perfil:
                usuario.foto_perfil.delete(save=False)
                usuario.foto_perfil = None
                usuario.save(update_fields=['foto_perfil', 'updated_at'])
            return Response(status=status.HTTP_204_NO_CONTENT)

        serializer = FotoPerfilSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if usuario.foto_perfil:
            usuario.foto_perfil.delete(save=False)
        foto = serializer.validated_data['foto']
        usuario.foto_perfil.save(f'usuario_{usuario.pk}.{foto.extension_real}', foto, save=False)
        usuario.save(update_fields=['foto_perfil', 'updated_at'])
        return Response(UsuarioSerializer(usuario).data)

    @action(detail=True, methods=['post'], url_path='cambiar-grupo')
    def cambiar_grupo(self, request, pk=None):
        """
        Cambia el grupo principal de un usuario.
        Se espera 'nombre_grupo' en el body.
        """
        usuario = self.get_object()

        if usuario.pk == request.user.pk:
            return Response(
                {"error": "No puedes cambiar tu propio rol."},
                status=status.HTTP_400_BAD_REQUEST
            )

        nombre_grupo = request.data.get('nombre_grupo')

        if not nombre_grupo:
            return Response(
                {"error": "Debe proporcionar 'nombre_grupo'"},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        try:
            grupo = Group.objects.get(name=nombre_grupo)
            # Reemplazamos todos los grupos por este nuevo "grupo principal"
            usuario.groups.set([grupo])
            return Response({
                "mensaje": f"Usuario {usuario.username} asignado al grupo {nombre_grupo}",
                "grupos": [g.name for g in usuario.groups.all()]
            })
        except Group.DoesNotExist:
            return Response(
                {"error": f"El grupo '{nombre_grupo}' no existe"},
                status=status.HTTP_404_NOT_FOUND
            )
