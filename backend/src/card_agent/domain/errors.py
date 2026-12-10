class CustomerNotFound(Exception):
    """No account exists for this customer id."""


class UpstreamTimeout(Exception):
    """The account system did not respond in time."""


class InvalidCategory(Exception):
    """The service request category is not a queue named in POL-SVC-006."""


class ConversationMismatch(Exception):
    """The conversation belongs to a different customer."""


class ModelsUnavailable(Exception):
    """Every model in the fallback chain failed."""


class PolicyDrift(Exception):
    """A policy check encodes wording that is no longer in the corpus."""
