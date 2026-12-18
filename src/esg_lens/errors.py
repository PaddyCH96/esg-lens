"""Domain failures expose safe messages while detailed causes remain in logs."""


class DomainError(Exception):
    status_code = 500
    detail = 'Analysis failed. See server logs.'


class CollectorError(DomainError):
    detail = 'Requested evidence sources are unavailable.'


class NlpError(DomainError):
    detail = 'NLP processing failed. See server logs.'


class ScoringError(DomainError):
    detail = 'Scoring failed. See server logs.'
