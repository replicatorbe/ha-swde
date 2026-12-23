"""Un faux site SWDE, au balisage relevé sur le vrai en décembre 2026."""

import json
import re
from dataclasses import dataclass, field

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

WORKS = "https://www.swde.be/fr/works?text=4960"


@pytest.fixture(autouse=True)
def _integration(enable_custom_integrations):
    """Rend l'intégration visible des tests."""


@dataclass
class Item:
    id: int
    status: str = "in-progress"
    kind: str = "incident"
    listed_start: str = "2026-12-23T07:23:29Z"
    detail_start: str = "2026-12-23T08:23:29Z"
    detail_end: str | None = "2026-12-23T16:30:00Z"
    disturbances: tuple = ("Coupure d’eau", "Baisse de pression")
    locality: str = "<p>Malmedy</p>"

    @property
    def path(self):
        return f"/fr/{self.kind}/4960-malmedy-une-intervention-sur-notre-reseau-est-en-cours-{self.id}"

    @property
    def article(self):
        return f"""<article class="node node--type-{self.kind} node--view-mode-works">
  <a href="{self.path}" rel="bookmark">
    <span class="works-locality"><span class="locality">Malmedy </span></span>
    <span class="works-date"><div class="field field--name-swde-works-start-date">
      <div class="field__item"><time datetime="{self.listed_start}" class="datetime">23 décembre 2026</time></div>
    </div></span>
    <span class="works-type"><span>Incident</span></span>
    <span class="works-status works-status-{self.status}"><span>…</span></span>
  </a></article>"""

    @property
    def detail(self):
        end = (
            f'<div class="field field--name-field-inc-end-date"><time datetime="{self.detail_end}">…</time></div>'
            if self.detail_end
            else ""
        )
        items = "".join(f'<div class="field__item">{text}</div>' for text in self.disturbances)
        return f"""<html><body><nav><a href="/fr/works">Incidents</a></nav>
<div class="field field--name-field-inc-startdate"><time datetime="{self.detail_start}">…</time></div>{end}
<h1><span class="field--name-title">4960 Malmedy : Une intervention n° {self.id}</span>
</h1>
<div class="field field--name-field-inc-desc"><div class="field__label">Résumé</div>
  <div class="field__item">réparation fuite conduite</div></div>
<div class="field field--name-field-locality"><div class="field__label">Commune(s)</div>
  <div class="field__item">{self.locality}</div></div>
<div class="field field--name-field-street"><div class="field__label">Rues concernées</div>
  <div class="field__item"><p>de la
 Mainry&nbsp;<br>Rue Haute</p><p>Rue Basse</p></div></div>
<div class="field field--name-field-perturbation field__items">{items}</div>
<div id="leaflet-map-node-incident-{self.id}-field-geofield"></div></body></html>"""


@dataclass
class Site:
    items: list = field(default_factory=list)
    with_map: bool = True

    def works(self):
        features = [
            {
                "entity_id": str(i.id),
                "lat": 50.44,
                "lon": 6.04,
                "title": f"4960 Malmedy : titre {i.id}",
                "popup": {"value": i.article},
            }
            for i in self.items
        ]
        settings = json.dumps({"leaflet": {"carte": {"features": features}}} if self.with_map else {})
        rows = "".join(i.article for i in self.items) or "Actuellement, aucun incident ne nous a été signalé"
        return f"""<html><head>
<script type="application/json" data-drupal-selector="drupal-settings-json">{settings}</script></head>
<body><div class="view view-works view-id-works">{rows}</div></body></html>"""

    def serve(self, mock, *, broken_details=()):
        """Met en place les réponses du site dans son état actuel."""
        mock.clear_requests()
        mock.get(re.compile(r"https://www\.swde\.be/fr/works\?text=\d{4}$"), text=self.works())
        for i in self.items:
            answer = {"status": 500} if i.id in broken_details else {"text": i.detail}
            mock.get(f"https://www.swde.be{i.path}", **answer)


@pytest.fixture
def site():
    return Site()


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(domain="swde", title="SWDE 4960", unique_id="4960", data={"postcode": "4960"})
    entry.add_to_hass(hass)
    return entry
