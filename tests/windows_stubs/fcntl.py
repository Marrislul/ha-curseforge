"""Stand-in so that Home Assistant can be imported on Windows (tests only)."""

LOCK_EX = LOCK_NB = LOCK_UN = 0


def flock(fd, operation):
    """Do nothing."""
