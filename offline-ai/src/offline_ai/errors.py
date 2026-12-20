class OfflineAIError(Exception):
    pass


class ConfigurationError(OfflineAIError):
    pass


class SafetyError(OfflineAIError):
    pass


class BackendError(OfflineAIError):
    pass
