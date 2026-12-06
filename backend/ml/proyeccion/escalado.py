"""Escalado robusto por variable (mediana y rango intercuartílico).

Se ajusta SOLO con las ventanas de entrenamiento de cada corrida (rezagos y
objetivos válidos). Es robusto porque las variaciones tienen colas pesadas
(bases chicas); la mediana y el IQR no se dejan arrastrar por los extremos.

Red v2: si las ventanas traen canales exógenos, se escalan aparte con la misma
regla (mediana e IQR de los rezagos exógenos de entrenamiento).
"""
import numpy as np

ESCALA_MINIMA = 1e-6


def _centro_y_escala(valores):
    centro = np.nanmedian(valores, axis=0)
    q75, q25 = np.nanpercentile(valores, [75, 25], axis=0)
    escala = (q75 - q25) / 1.349  # equivale a la desviación estándar en una normal
    respaldo = np.nanstd(valores, axis=0)
    escala = np.where(escala > ESCALA_MINIMA, escala, respaldo)
    return centro, np.where(escala > ESCALA_MINIMA, escala, 1.0)


class EscaladorRobusto:
    def __init__(self, centro=None, escala=None, centro_exogenas=None, escala_exogenas=None):
        self.centro = None if centro is None else np.asarray(centro, float)
        self.escala = None if escala is None else np.asarray(escala, float)
        self.centro_exogenas = None if centro_exogenas is None else np.asarray(centro_exogenas, float)
        self.escala_exogenas = None if escala_exogenas is None else np.asarray(escala_exogenas, float)

    def ajustar(self, ventanas):
        valores = np.concatenate([
            ventanas.rezagos.reshape(-1, 3),
            ventanas.objetivos.reshape(-1, 3),
        ])
        self.centro, self.escala = _centro_y_escala(valores)
        n_canales = ventanas.exogenas.shape[2]
        if n_canales:
            self.centro_exogenas, self.escala_exogenas = _centro_y_escala(
                ventanas.exogenas.reshape(-1, n_canales)
            )
        return self

    def transformar(self, x):
        return (np.asarray(x, float) - self.centro) / self.escala

    def invertir(self, z):
        return np.asarray(z, float) * self.escala + self.centro

    def transformar_exogenas(self, x):
        x = np.asarray(x, float)
        if x.shape[-1] == 0:
            return x
        return (x - self.centro_exogenas) / self.escala_exogenas

    def a_dict(self):
        datos = {"tipo": "robusto_mediana_iqr", "centro": self.centro.tolist(), "escala": self.escala.tolist()}
        if self.centro_exogenas is not None:
            datos["centro_exogenas"] = self.centro_exogenas.tolist()
            datos["escala_exogenas"] = self.escala_exogenas.tolist()
        return datos

    @classmethod
    def desde_dict(cls, datos):
        return cls(
            centro=datos["centro"], escala=datos["escala"],
            centro_exogenas=datos.get("centro_exogenas"), escala_exogenas=datos.get("escala_exogenas"),
        )
