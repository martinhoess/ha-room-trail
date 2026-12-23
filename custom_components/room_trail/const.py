"""Constants of Room Trail."""

from typing import Final

DOMAIN: Final = "room_trail"

CONF_PERSON: Final = "person"
SUBENTRY_ROOM: Final = "room"
CONF_AREA: Final = "area"
CONF_NEIGHBORS: Final = "neighbors"
CONF_MOTION: Final = "motion"
CONF_DOORS: Final = "doors"
CONF_PHONES: Final = "phones"
CONF_PHONE_TRACKER: Final = "phone_tracker"
CONF_SCANNERS: Final = "scanners"
CONF_MEDIA: Final = "media"
ENTITY_KEYS: Final = (CONF_MOTION, CONF_DOORS, CONF_PHONES, CONF_MEDIA)  # the fields of a room that hold entity ids

TICK_SECONDS: Final = 5
# Battery motion sensors that only talk on motion drop to unavailable in between; back with on after this long is motion.
ASLEEP_SECONDS: Final = 300
