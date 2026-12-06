"""Redes de pronóstico directo multi-salida (h = 1..H, 3 variables) en PyTorch.

- MLP: rezagos aplanados + trimestre objetivo (one-hot) + sector (one-hot).
- GRU: la secuencia de rezagos pasa por una GRU; su último estado se concatena
  con trimestre y sector antes de la capa de salida.

Red v2: los canales exógenos se agregan a cada paso de los rezagos (3 + K
entradas por paso) y los estáticos (posición fiscal y marca de inferencia
dudosa) a los extras. `calendario=False` quita el trimestre calendario de los
extras. Sin canales ni estáticos y con calendario, la red es la de v1.

Pérdida: L1 enmascarada (los objetivos NaN no cuentan) sobre los objetivos
escalados; L1 apunta a la mediana, coherente con evaluar por MAE.
Entrenamiento en CPU, determinista (semillas fijas y algoritmos deterministas).
"""
import random
from dataclasses import asdict, dataclass

import numpy as np
import torch
from torch import nn

LIMITE_ENTRADA = 5.0  # recorte de los rezagos escalados (colas extremas)
TAMANO_LOTE = 128
EPOCAS_MAXIMAS = 300
PACIENCIA = 30


@dataclass(frozen=True)
class Configuracion:
    tipo: str  # "mlp" o "gru"
    ventana: int
    oculto: int
    dropout: float = 0.1
    tasa_aprendizaje: float = 1e-3
    decaimiento_pesos: float = 1e-4
    calendario: bool = True  # trimestre calendario (one-hot) en los extras

    @property
    def nombre(self):
        sufijo = "" if self.calendario else "_sincal"
        return f"{self.tipo}_v{self.ventana}_o{self.oculto}{sufijo}"

    def a_dict(self):
        datos = asdict(self)
        if self.calendario:
            datos.pop("calendario")  # así los artefactos de v1 no cambian
        return datos


def fijar_semilla(semilla):
    random.seed(semilla)
    np.random.seed(semilla)
    torch.manual_seed(semilla)
    torch.use_deterministic_algorithms(True)


class RedMLP(nn.Module):
    def __init__(self, ventana, n_extras, oculto, horizonte, dropout, n_por_paso=3):
        super().__init__()
        self.horizonte = horizonte
        self.red = nn.Sequential(
            nn.Linear(ventana * n_por_paso + n_extras, oculto), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(oculto, oculto), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(oculto, horizonte * 3),
        )

    def forward(self, rezagos, extras):
        entrada = torch.cat([rezagos.flatten(1), extras], dim=1)
        return self.red(entrada).view(-1, self.horizonte, 3)


class RedGRU(nn.Module):
    def __init__(self, ventana, n_extras, oculto, horizonte, dropout, n_por_paso=3):
        super().__init__()
        self.horizonte = horizonte
        self.gru = nn.GRU(input_size=n_por_paso, hidden_size=oculto, batch_first=True)
        self.cabeza = nn.Sequential(
            nn.Linear(oculto + n_extras, oculto), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(oculto, horizonte * 3),
        )

    def forward(self, rezagos, extras):
        _, estado = self.gru(rezagos)
        return self.cabeza(torch.cat([estado[-1], extras], dim=1)).view(-1, self.horizonte, 3)


def construir_red(config, n_sectores, horizonte, n_canales=0, n_estaticos=0):
    clase = {"mlp": RedMLP, "gru": RedGRU}[config.tipo]
    n_extras = (4 if config.calendario else 0) + n_sectores + n_estaticos
    red = clase(config.ventana, n_extras, config.oculto, horizonte, config.dropout, n_por_paso=3 + n_canales)
    red.calendario = config.calendario
    return red


def tensores(ventanas, escalador, n_sectores, calendario=True):
    """Entradas escaladas (rezagos recortados, extras one-hot) y objetivos con máscara."""
    n = len(ventanas)
    rezagos = np.concatenate(
        [escalador.transformar(ventanas.rezagos), escalador.transformar_exogenas(ventanas.exogenas)], axis=2,
    )
    rezagos = np.clip(rezagos, -LIMITE_ENTRADA, LIMITE_ENTRADA)
    calendario_one_hot = np.zeros((n, 4 if calendario else 0))
    if calendario:
        calendario_one_hot[np.arange(n), ventanas.trimestre_objetivo - 1] = 1.0
    sector = np.zeros((n, n_sectores))
    sector[np.arange(n), ventanas.sector] = 1.0
    extras = np.concatenate([calendario_one_hot, sector, ventanas.estaticos], axis=1)
    objetivos = escalador.transformar(ventanas.objetivos)
    mascara = np.isfinite(objetivos)
    return (
        torch.tensor(rezagos, dtype=torch.float32),
        torch.tensor(extras, dtype=torch.float32),
        torch.tensor(np.nan_to_num(objetivos), dtype=torch.float32),
        torch.tensor(mascara, dtype=torch.float32),
    )


def puntaje(prediccion, objetivos):
    """Promedio, sobre las celdas (h, variable) con datos, del MAE de la
    variación logarítmica. Es la métrica de selección y de early stopping."""
    valores = []
    for h in range(objetivos.shape[1]):
        for v in range(objetivos.shape[2]):
            validos = np.isfinite(objetivos[:, h, v])
            if validos.any():
                valores.append(np.mean(np.abs(objetivos[validos, h, v] - prediccion[validos, h, v])))
    return float(np.mean(valores))


def _predecir_uno(red, rezagos, extras, escalador):
    red.eval()
    with torch.no_grad():
        salida = red(rezagos, extras).numpy()
    return escalador.invertir(salida)


def entrenar(config, entrenamiento, escalador, n_sectores, horizonte, semilla,
             validacion=None, epocas=None):
    """Entrena una red. Con `validacion` usa early stopping (paciencia) y
    devuelve la mejor época; sin ella entrena exactamente `epocas` épocas."""
    fijar_semilla(semilla)
    red = construir_red(
        config, n_sectores, horizonte,
        n_canales=entrenamiento.exogenas.shape[2], n_estaticos=entrenamiento.estaticos.shape[1],
    )
    optimizador = torch.optim.Adam(
        red.parameters(), lr=config.tasa_aprendizaje, weight_decay=config.decaimiento_pesos,
    )
    rezagos, extras, objetivos, mascara = tensores(entrenamiento, escalador, n_sectores, config.calendario)
    if validacion is not None:
        rezagos_val, extras_val, _, _ = tensores(validacion, escalador, n_sectores, config.calendario)
    generador = torch.Generator().manual_seed(semilla)
    n = rezagos.shape[0]
    total_epocas = epocas if epocas is not None else EPOCAS_MAXIMAS

    mejor = (float("inf"), 0, None)
    for epoca in range(1, total_epocas + 1):
        red.train()
        orden = torch.randperm(n, generator=generador)
        for inicio in range(0, n, TAMANO_LOTE):
            lote = orden[inicio:inicio + TAMANO_LOTE]
            salida = red(rezagos[lote], extras[lote])
            peso = mascara[lote]
            perdida = (torch.abs(salida - objetivos[lote]) * peso).sum() / peso.sum().clamp(min=1.0)
            optimizador.zero_grad()
            perdida.backward()
            optimizador.step()
        if validacion is None:
            continue
        valor = puntaje(_predecir_uno(red, rezagos_val, extras_val, escalador), validacion.objetivos)
        if valor < mejor[0] - 1e-6:
            mejor = (valor, epoca, {k: t.clone() for k, t in red.state_dict().items()})
        elif epoca - mejor[1] >= PACIENCIA:
            break

    if validacion is not None:
        red.load_state_dict(mejor[2])
        return red, mejor[1]
    return red, total_epocas


def predecir(redes, ventanas, escalador, n_sectores):
    """Promedio del ensamble, en unidades de variación logarítmica: (N, H, 3)."""
    calendario = getattr(redes[0], "calendario", True)
    rezagos, extras, _, _ = tensores(ventanas, escalador, n_sectores, calendario)
    return np.mean([_predecir_uno(red, rezagos, extras, escalador) for red in redes], axis=0)
