from dj_rest_auth.serializers import UserDetailsSerializer
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from apps.accounts.models import Usuario


class UsuarioSerializer(serializers.ModelSerializer):
    group_names = serializers.SerializerMethodField()
    profile_complete = serializers.SerializerMethodField()

    class Meta:
        model = Usuario

        fields = [
            'id_usuario',
            'username',
            'nombre',
            'apellido_paterno',
            'apellido_materno',
            'email',
            'ci',
            'fecha_nacimiento',
            'celular',
            'activo',
            'groups',
            'group_names',
            'profile_complete',
            'password'
        ]

        # groups y group_names son solo lectura para evitar cambios no autorizados via POST/PUT
        read_only_fields = ['id_usuario', 'groups', 'group_names', 'profile_complete']

        extra_kwargs = {
            'password': {
                'write_only': True
            }
        }

    def get_group_names(self, obj):
        return [group.name for group in obj.groups.all()]

    def get_profile_complete(self, obj):
        return obj.is_profile_complete

    def validate(self, attrs):
        # Contraseña definida por el Administrador: se aplican AUTH_PASSWORD_VALIDATORS.
        password = attrs.get('password')
        if password:
            usuario = self.instance or Usuario(
                **{campo: valor for campo, valor in attrs.items() if campo not in ('password', 'groups')}
            )
            try:
                validate_password(password, usuario)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({'password': list(exc.messages)})
        return attrs

    def create(self, validated_data):
        # Eliminamos cualquier intento de enviar groups desde el cliente (por si acaso)
        validated_data.pop('groups', None)
        password = validated_data.pop('password', None)

        user = Usuario(**validated_data)

        if password:
            user.set_password(password)

        user.save()
        return user

    def update(self, instance, validated_data):
        # Eliminamos cualquier intento de enviar groups desde el cliente
        validated_data.pop('groups', None)
        password = validated_data.pop('password', None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        if password:
            instance.set_password(password)

        instance.save()
        return instance


CAMPOS_PRIVADOS = ('ci', 'celular', 'fecha_nacimiento', 'password')


class UsuarioPublicoSerializer(UsuarioSerializer):
    """Vista reducida de un usuario, sin datos personales (CI, celular, nacimiento).

    Se usa en el listado y en el detalle de otro usuario para quien no es
    Administrador. Es solo de lectura.
    """

    class Meta(UsuarioSerializer.Meta):
        fields = [campo for campo in UsuarioSerializer.Meta.fields if campo not in CAMPOS_PRIVADOS]
        read_only_fields = fields


CAMPOS_PERFIL_EDITABLES = (
    'nombre', 'apellido_paterno', 'apellido_materno', 'ci', 'celular', 'fecha_nacimiento',
)


class PerfilPropioSerializer(UsuarioSerializer):
    """Perfil del usuario autenticado (/usuarios/me/).

    Devuelve los mismos datos que UsuarioSerializer, pero solo permite editar
    los datos personales: usuario, email, estado y contraseña son de solo
    lectura (la contraseña se cambia en /auth/password/change/).
    """

    class Meta(UsuarioSerializer.Meta):
        fields = [campo for campo in UsuarioSerializer.Meta.fields if campo != 'password']
        read_only_fields = [campo for campo in fields if campo not in CAMPOS_PERFIL_EDITABLES]


class DetallesUsuarioAuthSerializer(UserDetailsSerializer):
    """Serializer de /auth/user/ de dj-rest-auth sin edición de username ni email."""

    class Meta(UserDetailsSerializer.Meta):
        read_only_fields = ('email', 'username')


class CompletarPerfilSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuario
        fields = ['ci', 'celular', 'apellido_paterno', 'apellido_materno', 'nombre', 'fecha_nacimiento']

    def validate_ci(self, value):
        if not value:
            raise serializers.ValidationError("El CI es obligatorio para completar el perfil.")
        # La unicidad ya la valida el ModelSerializer por el campo unique=True del modelo, 
        # pero siendo explícitos para mayor claridad en el error de Sprint.
        if Usuario.objects.exclude(pk=self.instance.pk).filter(ci=value).exists():
            raise serializers.ValidationError("Este CI ya está registrado.")
        return value

    def validate_apellido_paterno(self, value):
        if not value:
            raise serializers.ValidationError("El apellido paterno es obligatorio.")
        return value

    def validate_celular(self, value):
        if not value:
            raise serializers.ValidationError("El número de celular es obligatorio.")
        if len(value) < 7:
            raise serializers.ValidationError("Número de celular no válido.")
        return value
