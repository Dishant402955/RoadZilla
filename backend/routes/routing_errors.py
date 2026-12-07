"""Public routing failure categories for API error mapping."""

class RoutingConfigurationError(Exception):
    pass


class RoutingProviderError(Exception):
    pass


class RoutingTimeoutError(Exception):
    pass


class RoutingRateLimitError(Exception):
    pass

