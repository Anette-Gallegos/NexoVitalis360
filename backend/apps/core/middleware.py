from . import audit


class AuditContextMiddleware:
    """Captura la IP de origen y abre el contexto de auditoría de la petición.

    El usuario autenticado lo fija AuditViewMixin tras la autenticación JWT.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = audit.iniciar_contexto(ip=audit.obtener_ip_cliente(request))
        try:
            return self.get_response(request)
        finally:
            audit.finalizar_contexto(token)