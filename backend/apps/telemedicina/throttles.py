from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


class _ThrottleConfigurable(SimpleRateThrottle):
    setting_name = ""
    default_rate = "30/min"

    def get_rate(self):
        return getattr(settings, self.setting_name, self.default_rate)

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class AccesoPublicoThrottle(_ThrottleConfigurable):
    scope = "telemedicina_acceso"
    setting_name = "TELEMEDICINA_THROTTLE_ACCESO"
    default_rate = "30/min"


class ValidarEncuestaThrottle(_ThrottleConfigurable):
    scope = "telemedicina_validar"
    setting_name = "TELEMEDICINA_THROTTLE_VALIDAR"
    default_rate = "60/hour"


class ResponderEncuestaThrottle(_ThrottleConfigurable):
    scope = "telemedicina_responder"
    setting_name = "TELEMEDICINA_THROTTLE_RESPONDER"
    default_rate = "10/hour"
