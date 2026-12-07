from django.dispatch import Signal

# Se emite (on_commit) al firmar y cerrar una evolución. PKG-02 puede suscribirse
# para transicionar la cita a ATENDIDA (F15 → B4) sin acoplar este paquete a citas.services.
evolucion_cerrada = Signal()
