import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _cache_limpia():
    """Aísla cada prueba del historial de throttling guardado en la caché.

    La caché LocMem vive durante todo el proceso de pytest; sin limpiarla, las
    peticiones de una prueba consumirían el cupo de las siguientes.
    """
    cache.clear()
    yield
    cache.clear()
