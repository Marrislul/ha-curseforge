"""Stand-in so that Home Assistant can be imported on Windows (tests only)."""

RLIMIT_NOFILE = 0


def getrlimit(resource):
    """Return a fixed limit."""
    return (2048, 2048)


def setrlimit(resource, limits):
    """Do nothing."""
