"""Lecture des pages publiques de swde.be, sans rien de Home Assistant.

La SWDE ne publie pas d'API. Deux pages servent :

- la recherche par code postal, qui donne le statut, le début et, dans les
  réglages de la carte, l'identifiant et la position de chaque incident ;
- la page de l'incident : fin prévue, perturbations, localités et rues.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Any
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag

BASE_URL = "https://www.swde.be"
WORKS_URL = f"{BASE_URL}/fr/works"
INCIDENT_PATH = "/fr/incident/"
BRUSSELS = ZoneInfo("Europe/Brussels")


class LayoutError(Exception):
    """La page n'a pas la forme attendue : le site a sans doute changé."""


@dataclass(frozen=True, slots=True)
class Incident:
    """Un incident du réseau d'eau."""

    url: str
    id: int | None = None
    title: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    summary: str | None = None
    disturbances: tuple[str, ...] = ()
    localities: tuple[str, ...] = ()
    streets: tuple[str, ...] = ()
    latitude: float | None = None
    longitude: float | None = None

    def as_dict(self) -> dict[str, Any]:
        """Forme lisible par les automatisations, et enregistrable."""
        data = asdict(self)
        for key in ("start", "end"):
            data[key] = data[key].isoformat() if data[key] else None
        for key in ("disturbances", "localities", "streets"):
            data[key] = list(data[key])
        return data


def _text(node: Tag) -> str:
    return " ".join(node.get_text(" ").split())


def _datetime(node: Tag | None) -> datetime | None:
    found = node.select_one("time[datetime]") if node else None
    try:
        return datetime.fromisoformat(str(found["datetime"])) if found else None
    except ValueError:
        return None


def _markers(soup: BeautifulSoup) -> dict[str, dict[str, Any]]:
    """Les repères de la carte, par chemin de page. Facultatifs."""
    script = soup.select_one('script[data-drupal-selector="drupal-settings-json"]')
    markers: dict[str, dict[str, Any]] = {}
    try:
        maps = json.loads(script.get_text())["leaflet"].values() if script else ()
        for leaflet in maps:
            for feature in leaflet["features"]:
                if link := re.search(r'href="([^"]+)"', feature["popup"]["value"]):
                    markers[urlsplit(link[1]).path] = feature
    except AttributeError, KeyError, TypeError, ValueError:
        pass
    return markers


def _marker_fields(marker: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name, key, kind in (("id", "entity_id", int), ("latitude", "lat", float), ("longitude", "lon", float)):
        try:
            fields[name] = kind(marker[key])
        except KeyError, TypeError, ValueError:
            continue
    if isinstance(title := marker.get("title"), str) and title.strip():
        fields["title"] = " ".join(title.split())
    return fields


def parse_active(html: str) -> list[Incident]:
    """Les incidents en cours d'une page de recherche, sans leur détail."""
    soup = BeautifulSoup(html, "html.parser")
    if not soup.select_one(".view-id-works"):
        raise LayoutError("liste des incidents introuvable")
    markers = _markers(soup)
    incidents: dict[str, Incident] = {}
    links = [
        link
        for link in soup.select("a[href]")
        if urlsplit(str(link["href"])).path.startswith(INCIDENT_PATH) and link.find_parent("article")
    ]
    # Le statut se lit dans la classe CSS : l'adresse d'un incident résolu
    # peut très bien contenir « est-en-cours ».
    if links and not any(link.select_one(".works-status-in-progress, .works-status-solved") for link in links):
        raise LayoutError("statut des incidents introuvable")
    for link in links:
        path = urlsplit(str(link["href"])).path
        if link.select_one(".works-status-in-progress"):
            locality = link.select_one(".locality")
            incidents[path] = Incident(
                url=urljoin(BASE_URL, path),
                start=_datetime(link),
                localities=(_text(locality),) if locality and _text(locality) else (),
                **_marker_fields(markers.get(path, {})),
            )
    return list(incidents.values())


def _lines(node: Tag) -> tuple[str, ...]:
    """Les noms d'un champ libre : une liste, des paragraphes ou des retours à la ligne."""
    for style in node.select("style, meta"):
        style.decompose()
    for block in node.select("br, p, li, div"):
        block.insert_after("\0")  # les retours à la ligne du code HTML, eux, ne séparent rien
    names = (" ".join(line.split()).strip(" ,;") for line in node.get_text().split("\0"))
    return tuple(dict.fromkeys(name for name in names if name))


def parse_detail(html: str, listed: Incident) -> Incident:
    """Complète un incident de la liste avec sa propre page."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("h1")
    start_field = soup.select_one(".field--name-field-inc-startdate")
    if not title or not start_field:
        raise LayoutError("détail de l'incident introuvable")

    def item(name: str) -> Tag | None:
        return soup.select_one(f".field--name-field-{name} .field__item")

    changes: dict[str, Any] = {"title": _text(title) or listed.title}
    leaflet = soup.select_one('[id^="leaflet-map-node-incident-"]')
    if listed.id is None and leaflet and (found := re.search(r"incident-(\d+)", str(leaflet["id"]))):
        changes["id"] = int(found[1])

    # Cette page étiquette « Z » (UTC) des heures belges, alors que la liste
    # donne la véritable heure UTC du même début. Si un jour les deux
    # concordent, le défaut est corrigé et l'étiquette est crue.
    start, end = _datetime(start_field), _datetime(soup.select_one(".field--name-field-inc-end-date"))
    honest = start is not None and start == listed.start

    def corrected(value: datetime | None) -> datetime | None:
        return value if value is None or honest else value.replace(tzinfo=BRUSSELS)

    changes["start"] = listed.start or corrected(start)
    changes["end"] = corrected(end)

    if summary := item("inc-desc"):
        changes["summary"] = _text(summary) or None
    if streets := item("street"):
        changes["streets"] = _lines(streets)
    if (locality := item("locality")) and (names := _lines(locality)):
        changes["localities"] = names
    items = soup.select(".field--name-field-perturbation .field__item")
    changes["disturbances"] = tuple(dict.fromkeys(text for node in items if (text := _text(node))))
    return replace(listed, **changes)
