from rest_framework import serializers

from apps.analytics.models import VersionModeloProyeccion


def _nombre_usuario(usuario):
    if usuario is None:
        return None
    return usuario.nombre or usuario.username


class VersionModeloProyeccionSerializer(serializers.ModelSerializer):
    """Historial de versiones: sin pesos ni proyecciones (solo metadatos y métricas)."""

    entrenada_por = serializers.SerializerMethodField()
    activada_por = serializers.SerializerMethodField()

    class Meta:
        model = VersionModeloProyeccion
        fields = [
            "id_version",
            "etiqueta",
            "receta",
            "estado",
            "fecha_entrenamiento",
            "datos_hasta",
            "snapshot_sha256",
            "metricas",
            "entrenada_por",
            "activada_por",
            "fecha_activacion",
            "motivo_decision",
        ]

    def get_entrenada_por(self, version):
        return _nombre_usuario(version.entrenada_por)

    def get_activada_por(self, version):
        return _nombre_usuario(version.activada_por)
