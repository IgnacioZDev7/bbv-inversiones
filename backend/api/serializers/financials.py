import re

from django.utils import timezone
from rest_framework import serializers

from apps.financials.models import Empresa, SectorEmpresa, ReporteFinanciero

GESTION_MINIMA = 2000
TRIMESTRE_MINIMO = 1
TRIMESTRE_MAXIMO = 4

# Código de emisor de la BBV: letras mayúsculas y números, sin espacios.
PATRON_CODIGO_BBV = re.compile(r"^[A-Z0-9]{2,20}$")


def gestion_maxima():
    return timezone.localdate().year


def validar_gestion(valor):
    """La gestión debe estar entre 2000 y el año actual."""
    maxima = gestion_maxima()
    if valor is None or not (GESTION_MINIMA <= valor <= maxima):
        raise serializers.ValidationError(
            f"La gestión debe estar entre {GESTION_MINIMA} y {maxima}."
        )
    return valor


def validar_trimestre(valor):
    """El trimestre es opcional (reportes anuales); si viene, va de 1 a 4."""
    if valor is not None and not (TRIMESTRE_MINIMO <= valor <= TRIMESTRE_MAXIMO):
        raise serializers.ValidationError(
            f"El trimestre debe estar entre {TRIMESTRE_MINIMO} y {TRIMESTRE_MAXIMO}."
        )
    return valor


class SectorEmpresaSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(
        max_length=100,
        trim_whitespace=True,
        error_messages={
            "blank": "El nombre del sector es obligatorio.",
            "required": "El nombre del sector es obligatorio.",
            "max_length": "El nombre del sector no puede superar los 100 caracteres.",
        },
    )
    descripcion = serializers.CharField(
        max_length=1000, required=False, allow_blank=True, allow_null=True, trim_whitespace=True
    )

    class Meta:
        model = SectorEmpresa
        fields = '__all__'

    def validate_nombre(self, valor):
        # El modelo no tiene unique en nombre: se valida aquí, sin distinguir
        # mayúsculas, para no requerir una migración.
        existentes = SectorEmpresa.objects.filter(nombre__iexact=valor)
        if self.instance is not None:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise serializers.ValidationError("Ya existe un sector con ese nombre.")
        return valor


class EmpresaSerializer(serializers.ModelSerializer):
    sector_nombre = serializers.ReadOnlyField(source='sector.nombre')
    nombre = serializers.CharField(
        max_length=255,
        trim_whitespace=True,
        error_messages={
            "blank": "El nombre de la empresa es obligatorio.",
            "required": "El nombre de la empresa es obligatorio.",
            "max_length": "El nombre no puede superar los 255 caracteres.",
        },
    )
    sigla = serializers.CharField(
        max_length=20, required=False, allow_blank=True, allow_null=True, trim_whitespace=True
    )
    descripcion = serializers.CharField(
        max_length=2000, required=False, allow_blank=True, allow_null=True, trim_whitespace=True
    )

    class Meta:
        model = Empresa
        fields = '__all__'
        extra_kwargs = {
            "codigo_bbv": {
                # La unicidad la revisa validate_codigo_bbv, sin distinguir mayúsculas.
                "validators": [],
                "error_messages": {
                    "blank": "El código BBV es obligatorio.",
                    "required": "El código BBV es obligatorio.",
                }
            },
            "sector": {
                "error_messages": {
                    "required": "El sector es obligatorio.",
                    "null": "El sector es obligatorio.",
                    "does_not_exist": "El sector seleccionado no existe.",
                }
            },
        }

    def validate_codigo_bbv(self, valor):
        codigo = (valor or "").strip().upper()
        if not PATRON_CODIGO_BBV.match(codigo):
            raise serializers.ValidationError(
                "El código BBV debe tener entre 2 y 20 letras o números, sin espacios."
            )
        existentes = Empresa.objects.filter(codigo_bbv__iexact=codigo)
        if self.instance is not None:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise serializers.ValidationError("Ya existe una empresa con ese código BBV.")
        return codigo


class ReporteFinancieroSerializer(serializers.ModelSerializer):
    empresa_nombre = serializers.ReadOnlyField(source='empresa.nombre')

    class Meta:
        model = ReporteFinanciero
        fields = '__all__'
        # Los datos del archivo los escribe el pipeline de ingesta, no el cliente.
        read_only_fields = (
            "nombre_archivo",
            "ruta_archivo",
            "hash_archivo",
            "tamano_archivo",
            "fecha_descarga",
            "datos_extraidos_json",
            "unidad",
        )

    def validate_gestion(self, valor):
        return validar_gestion(valor)

    def validate_trimestre(self, valor):
        return validar_trimestre(valor)
