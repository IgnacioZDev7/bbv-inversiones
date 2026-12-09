"""Contraseñas y claves de prueba generadas en tiempo de ejecución.

Ninguna prueba debe llevar una contraseña literal en el código: los escáneres
de secretos las reportan aunque sean de prueba.
"""
import secrets


def clave_segura() -> str:
    """Contraseña aleatoria que cumple validate_password."""
    return secrets.token_urlsafe(16) + "Aa1!"


def clave_corta(longitud: int = 3) -> str:
    """Contraseña demasiado corta, para probar rechazos."""
    return "x" * longitud


def clave_numerica(longitud: int = 8) -> str:
    """Contraseña solo numérica y común (1234…), para probar rechazos."""
    return "".join(str(digito % 10) for digito in range(1, longitud + 1))


def secret_key_prueba() -> str:
    """SECRET_KEY aleatoria y larga, para simular producción."""
    return secrets.token_urlsafe(48)
