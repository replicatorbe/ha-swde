"""Constantes de l'intégration SWDE."""

from datetime import timedelta

DOMAIN = "swde"
VERSION = "0.1.0"
PROJECT = "https://github.com/replicatorbe/ha-swde"

CONF_POSTCODE = "postcode"
CONF_INTERVAL = "interval"

# Le site n'est pas lu plus souvent : un incident dure des heures.
DEFAULT_INTERVAL = MIN_INTERVAL = 15
MAX_INTERVAL = 1440

# Après un échec, le site a une heure de repos.
RETRY_DELAY = timedelta(hours=1)
# Échecs d'affilée après lesquels les valeurs connues sont jugées périmées.
MAX_FAILURES = 3
# Le détail d'un incident change peu : une lecture par heure suffit.
DETAIL_TTL = timedelta(hours=1)
# Deux lectures demandées à la main sont espacées d'au moins cinq minutes.
MANUAL_DELAY = timedelta(minutes=5)

EVENT_NEW = "new_incident"
EVENT_RESOLVED = "resolved_incident"
