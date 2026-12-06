"""
Serializadores para los endpoints biométricos.

Define la estructura de entrada/salida de:
- POST /api/biometrics/verify/   (verificación facial)
- POST /api/biometrics/liveness/ (detección de actividad)
"""

from rest_framework import serializers

# Rekognition y Textract solo aceptan JPEG y PNG.
FORMATOS_PERMITIDOS = {"JPEG", "PNG"}
TAMANO_MAXIMO_IMAGEN = 10 * 1024 * 1024


def validar_imagen_biometrica(value, etiqueta):
    """Valida tamaño y formato real de una imagen ya decodificada por Pillow.

    `ImageField` comprueba que el contenido sea una imagen; aquí se restringe
    al formato detectado por Pillow (no a la extensión ni al Content-Type que
    declara el cliente) y al tamaño máximo.
    """
    if value.size > TAMANO_MAXIMO_IMAGEN:
        raise serializers.ValidationError(f"{etiqueta} no debe exceder 10 MB.")
    formato = getattr(getattr(value, "image", None), "format", None)
    if formato not in FORMATOS_PERMITIDOS:
        raise serializers.ValidationError(f"{etiqueta} debe ser una imagen JPEG o PNG.")
    return value


class VerifyIdentitySerializer(serializers.Serializer):
    """
    Recibe dos imágenes: foto del carnet de identidad y selfie en vivo.

    Campos:
        carnet_image: archivo de imagen (JPEG/PNG) del documento
        selfie_image: archivo de imagen (JPEG/PNG) de la selfie
    """
    carnet_image = serializers.ImageField(
        allow_empty_file=False,
        help_text="Fotografía del carnet de identidad (JPEG/PNG)",
    )
    selfie_image = serializers.ImageField(
        allow_empty_file=False,
        help_text="Selfie en vivo para comparación (JPEG/PNG)",
    )

    def validate_carnet_image(self, value):
        return validar_imagen_biometrica(value, "La imagen del carnet")

    def validate_selfie_image(self, value):
        return validar_imagen_biometrica(value, "La selfie")


class VerifyIdentityResponseSerializer(serializers.Serializer):
    """
    Respuesta del endpoint de verificación facial.

    Campos:
        verified (bool): True si la similitud supera el umbral
        similarity (float): porcentaje de similitud (0-100)
        message (str): mensaje descriptivo del resultado
    """
    verified = serializers.BooleanField()
    similarity = serializers.FloatField()
    message = serializers.CharField()


class LivenessSerializer(serializers.Serializer):
    """
    Recibe una selfie para análisis de actividad (liveness).

    Campos:
        selfie_image: archivo de imagen (JPEG/PNG) de la selfie
    """
    selfie_image = serializers.ImageField(
        allow_empty_file=False,
        help_text="Selfie para detección de actividad (JPEG/PNG)",
    )

    def validate_selfie_image(self, value):
        return validar_imagen_biometrica(value, "La selfie")


class LivenessResponseSerializer(serializers.Serializer):
    """
    Respuesta del endpoint de detección de actividad.

    Campos:
        alive (bool): True si se confirma actividad (rostro, ojos abiertos, pose frontal)
        confidence (float): score de confianza compuesto (0-100)
        details (list): lista de chequeos individuales con resultado
    """
    alive = serializers.BooleanField()
    confidence = serializers.FloatField()
    details = serializers.ListField(child=serializers.DictField(), required=False)


class DocumentValidationSerializer(serializers.Serializer):
    """
    Recibe la foto del carnet de identidad para extraer y validar datos
    mediante Amazon Textract.

    Campos:
        carnet_image: archivo de imagen (JPEG/PNG) del documento
    """
    carnet_image = serializers.ImageField(
        allow_empty_file=False,
        help_text="Fotografía del carnet de identidad (JPEG/PNG)",
    )

    def validate_carnet_image(self, value):
        return validar_imagen_biometrica(value, "La imagen del carnet")


class DocumentValidationResponseSerializer(serializers.Serializer):
    """
    Respuesta del endpoint de validación documental.

    Campos:
        valid (bool): True si el documento coincide con el perfil del usuario
        ci_match (bool): True si el número de CI coincide
        name_match (bool): True si el nombre/apellido coincide
        message (str): mensaje descriptivo del resultado
        extracted (dict): datos extraídos del documento (ci, nombres, apellidos)
    """
    valid = serializers.BooleanField()
    ci_match = serializers.BooleanField()
    name_match = serializers.BooleanField()
    message = serializers.CharField()
    extracted = serializers.DictField()


class PoseVerificationSerializer(serializers.Serializer):
    """
    Recibe 3 imágenes (frente, izquierda, derecha) para verificar
    que el usuario giró la cabeza en distintas direcciones.

    Campos:
        image_front: foto mirando al frente
        image_left: foto mirando a la izquierda
        image_right: foto mirando a la derecha
    """
    image_front = serializers.ImageField(allow_empty_file=False)
    image_left = serializers.ImageField(allow_empty_file=False)
    image_right = serializers.ImageField(allow_empty_file=False)

    def validate_image_front(self, value):
        return validar_imagen_biometrica(value, "La imagen frontal")

    def validate_image_left(self, value):
        return validar_imagen_biometrica(value, "La imagen izquierda")

    def validate_image_right(self, value):
        return validar_imagen_biometrica(value, "La imagen derecha")


class PoseVerificationResponseSerializer(serializers.Serializer):
    """
    Respuesta del endpoint de verificación de poses.

    Campos:
        poses_valid (bool): True si las 3 poses son válidas
        yaws (list): ángulos Yaw de cada captura
        message (str): mensaje descriptivo
    """
    poses_valid = serializers.BooleanField()
    yaws = serializers.ListField(child=serializers.FloatField(allow_null=True))
    message = serializers.CharField()
