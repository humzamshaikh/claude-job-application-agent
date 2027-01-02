"""Job Shortlist: gather postings, filter them, and check resumes. No AI in here."""

__version__ = "0.2.0"


class UserError(Exception):
    """A problem the person can fix. The message is shown as it is, without a traceback."""
