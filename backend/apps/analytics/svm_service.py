"""
Servicio de inferencia del modelo SVM de clasificación de salud financiera.

DESCONECTADO: su único consumidor era el simulador (/api/simulator/), que se
retiró porque lo reemplaza la Proyección financiera. Ninguna ruta en
ejecución lo importa; se conserva a la espera de su reemplazo por una
clasificación por reglas (bien / en observación / en riesgo).

El modelo (financial_health_svm.pkl) y su scaler (financial_health_scaler.pkl)
se entrenaron fuera de este proyecto (notebook de Google Colab) sobre
financial_health_dataset.csv, usando EXACTAMENTE las 6 variables definidas
en FEATURE_ORDER. Estas 6 variables ya son calculadas por
SimulationService.compute_indicators() — este módulo NO recalcula ninguna
fórmula financiera nueva, solo consume los valores ya producidos por el
sistema y los pasa al modelo entrenado.

Carga perezosa (lazy) y cacheada en memoria de proceso: los .pkl se leen
del disco una sola vez (en el primer uso), no en cada predicción ni en
cada arranque del servidor.
"""

import warnings

import joblib
import numpy as np
import pandas as pd
from django.conf import settings

# Orden EXACTO de columnas usado durante el entrenamiento (ver Celda 8 y
# Celda 10 del notebook: StandardScaler/SVC se ajustaron con este orden).
# Debe coincidir 1:1 con feature_names_in_ del scaler entrenado.
FEATURE_ORDER = [
    "liquidez_corriente",
    "endeudamiento",
    "solvencia",
    "endeudamiento_patrimonial",
    "crecimiento_patrimonial",
    "crecimiento_activos",
]

MODELS_DIR = settings.BASE_DIR / "ml_models"
SVM_PATH = MODELS_DIR / "financial_health_svm.pkl"
SCALER_PATH = MODELS_DIR / "financial_health_scaler.pkl"

# Cache de proceso. None hasta el primer uso; permanece cargado mientras
# viva el proceso de Django (gunicorn/runserver), igual que cualquier
# singleton de configuración.
_svm = None
_scaler = None
_load_error = None
_load_attempted = False


def _load_models():
    """Carga los .pkl una sola vez. Si falla, deja constancia en
    _load_error y predict_financial_health() devolverá None de forma
    segura en cada llamada posterior, sin reintentar la carga ni lanzar
    excepciones hacia quien la invoque."""
    global _svm, _scaler, _load_error, _load_attempted

    if _load_attempted:
        return
    _load_attempted = True

    try:
        with warnings.catch_warnings():
            # El modelo se entrenó en Colab con scikit-learn 1.6.1; el
            # backend puede correr con una versión distinta de scikit-learn.
            # sklearn emite InconsistentVersionWarning en ese caso (no es un
            # error fatal, pero se documenta explícitamente: ver sección de
            # "posibles errores" en la respuesta entregada al usuario).
            warnings.simplefilter("ignore")
            _svm = joblib.load(SVM_PATH)
            _scaler = joblib.load(SCALER_PATH)
    except FileNotFoundError as exc:
        _load_error = (
            f"No se encontraron los archivos del modelo SVM en {MODELS_DIR}: {exc}"
        )
    except Exception as exc:  # noqa: BLE001 - error de carga de un artefacto externo
        _load_error = f"Error cargando el modelo SVM o el scaler: {exc}"


def get_load_error():
    """Expone el último error de carga (o None), útil para logging/diagnóstico
    sin tener que volver a intentar cargar el modelo."""
    _load_models()
    return _load_error


def predict_financial_health(indicators: dict):
    """
    Ejecuta la predicción del SVM de salud financiera.

    Parámetros
    ----------
    indicators : dict
        Debe contener (como float o algo convertible a float) las 6 claves
        de FEATURE_ORDER: liquidez_corriente, endeudamiento, solvencia,
        endeudamiento_patrimonial, crecimiento_patrimonial,
        crecimiento_activos. Estos valores deben venir ya calculados por
        SimulationService.compute_indicators() — esta función no calcula
        ningún ratio, solo escala y predice.

    Retorna
    -------
    dict | None
        {"clasificacion_svm": str, "confianza_svm": float} si la predicción
        fue posible, o None si el modelo no está disponible o faltan datos.
        Nunca lanza una excepción hacia el caller: un fallo en el SVM jamás
        debe romper la simulación financiera existente.
    """
    _load_models()
    if _svm is None or _scaler is None:
        return None

    try:
        valores = [float(indicators[clave]) for clave in FEATURE_ORDER]
    except (KeyError, TypeError, ValueError):
        # Falta alguna variable o no es numérica (ej. crecimiento_patrimonial
        # en None porque la empresa no tiene 2 periodos válidos todavía).
        return None

    if not all(np.isfinite(v) for v in valores):
        return None

    try:
        # DataFrame con los mismos nombres de columna usados al entrenar el
        # scaler, para que coincida exactamente con feature_names_in_ y no
        # dependa solo del orden posicional.
        X = pd.DataFrame([valores], columns=FEATURE_ORDER)
        X_scaled = _scaler.transform(X)

        clasificacion = str(_svm.predict(X_scaled)[0])

        if getattr(_svm, "probability", False):
            # Camino NO utilizado actualmente: el modelo cargado se
            # entrenó con probability=False (confirmado al inspeccionar
            # financial_health_svm.pkl: svm.probability == False). Se deja
            # implementado por si en el futuro se reentrena con
            # probability=True, en cuyo caso predict_proba() sí da
            # probabilidades calibradas reales.
            proba = _svm.predict_proba(X_scaled)[0]
            confianza = float(np.max(proba) * 100)
        else:
            # LIMITACIÓN DOCUMENTADA: decision_function() devuelve márgenes
            # de decisión OvR (uno por clase, sklearn con
            # decision_function_shape='ovr'), NO probabilidades. Se aplica
            # softmax sobre esos márgenes únicamente para obtener un número
            # entre 0 y 100 interpretable como "confianza relativa" del
            # modelo en la clase ganadora frente a las demás. Esto NO es una
            # probabilidad estadística calibrada (no equivale a
            # predict_proba) — es una heurística de presentación. Para
            # obtener una probabilidad real habría que reentrenar el SVM
            # con probability=True (lo que añade el costo de una validación
            # cruzada interna adicional durante el entrenamiento).
            scores = _svm.decision_function(X_scaled)[0]
            exp_scores = np.exp(scores - np.max(scores))
            softmax = exp_scores / exp_scores.sum()
            confianza = float(np.max(softmax) * 100)

        return {
            "clasificacion_svm": clasificacion,
            "confianza_svm": round(confianza, 2),
        }
    except Exception:  # noqa: BLE001 - cualquier fallo de inferencia es no-fatal
        return None
