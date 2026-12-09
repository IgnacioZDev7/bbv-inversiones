from rest_framework import serializers

from apps.audit.models import BitacoraSistema


class BitacoraListaSerializer(serializers.ModelSerializer):
    """Fila del listado: sin los valores anterior/nuevo (pueden ser grandes)."""

    accion_display = serializers.CharField(source="get_accion_display", read_only=True)
    origen_display = serializers.CharField(source="get_origen_display", read_only=True)
    modulo_display = serializers.CharField(source="get_modulo_display", read_only=True)

    class Meta:
        model = BitacoraSistema
        fields = [
            "id_bitacora",
            "fecha",
            "usuario",
            "usuario_nombre",
            "rol",
            "accion",
            "accion_display",
            "modulo",
            "modulo_display",
            "tabla",
            "id_registro",
            "origen",
            "origen_display",
            "ip",
            "user_agent",
            "descripcion",
        ]
        read_only_fields = fields


class BitacoraDetalleSerializer(BitacoraListaSerializer):
    """Detalle: agrega los valores y la tabla de diferencias campo a campo."""

    cambios = serializers.SerializerMethodField()

    class Meta(BitacoraListaSerializer.Meta):
        fields = BitacoraListaSerializer.Meta.fields + ["valor_anterior", "valor_nuevo", "cambios"]
        read_only_fields = fields

    def get_cambios(self, obj):
        anterior = obj.valor_anterior if isinstance(obj.valor_anterior, dict) else {}
        nuevo = obj.valor_nuevo if isinstance(obj.valor_nuevo, dict) else {}
        campos = list(dict.fromkeys([*anterior, *nuevo]))
        return [
            {"campo": campo, "anterior": anterior.get(campo), "nuevo": nuevo.get(campo)}
            for campo in campos
        ]
