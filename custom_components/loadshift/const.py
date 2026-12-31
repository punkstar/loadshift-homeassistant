"""Constants for the LoadShift integration."""

from datetime import timedelta

DOMAIN = "loadshift"
DEFAULT_URL = "https://loadshift.app"

CONF_PLANT_ID = "plant_id"

LIVE_INTERVAL = timedelta(minutes=5)
STATISTICS_INTERVAL = timedelta(hours=1)
# Each sync rewrites this much of the past, so late or corrected readings
# land in the right hour (intent HA-8).
REWRITE_WINDOW = timedelta(hours=48)
# The most LoadShift answers in one statistics request (intent HA-7).
MAX_REQUEST = timedelta(days=31)

WORK_MODES = ["import", "export", "self_use"]
