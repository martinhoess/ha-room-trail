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
CONF_ACTIONS: Final = "actions"
ENTITY_KEYS: Final = (CONF_MOTION, CONF_DOORS, CONF_PHONES, CONF_MEDIA, CONF_ACTIONS)  # fields with entity ids

ATTR_ON: Final = "on"  # stored with the room sensor: the motion sensors that were on

TICK_SECONDS: Final = 5
SETTLE_SECONDS: Final = 60  # after the start of Home Assistant: devices of the restored room may still connect
# Battery motion sensors that only talk on motion drop to unavailable in between; back with on after this long is motion.
ASLEEP_SECONDS: Final = 300
