"""Settings para pytest (ver pytest.ini).

pytest-django carga los settings antes de importar cualquier conftest.py, así
que las variables que necesita la suite se fijan aquí, antes de importar
core.settings. Con setdefault, un valor ya presente en el entorno del proceso
tiene prioridad; el .env del desarrollador no, porque load_dotenv no
sobrescribe variables existentes.
"""
import os

os.environ.setdefault('DJANGO_DEBUG', 'True')

from core.settings import *  # noqa: E402,F401,F403

# Las pruebas no escriben backend/logs/seguridad.log: el logger 'seguridad'
# queda solo con la consola (que pytest captura).
LOGGING['handlers'].pop('archivo_seguridad', None)  # noqa: F405
LOGGING['loggers']['seguridad']['handlers'] = ['consola']  # noqa: F405
