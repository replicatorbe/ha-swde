<img src="custom_components/swde/brand/icon.png" align="right" width="110" alt="">

# SWDE pour Home Assistant

Les coupures d'eau, baisses de pression et problèmes de qualité annoncés par la
**SWDE** (Société wallonne des eaux) pour votre code postal, dans Home Assistant.

*[English summary below](#english)*

- un ou plusieurs codes postaux, ajoutés depuis l'interface ;
- un événement à chaque **nouvel incident** et à chaque **incident résolu** ;
- une automatisation prête à l'emploi pour vos alertes ;
- aucun compte ni clé.

> Projet indépendant, sans lien avec la SWDE. Les informations viennent des pages
> publiques de [swde.be](https://www.swde.be/fr/works), qui font seules foi.

## Installation

Il faut Home Assistant 2026.3 ou plus récent.

### Avec HACS

[![Ouvrir dans HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=replicatorbe&repository=ha-swde&category=integration)

Ou à la main : menu ⋮ → **Dépôts personnalisés** → `https://github.com/replicatorbe/ha-swde`,
type **Intégration**. Téléchargez, puis redémarrez Home Assistant.

### Sans HACS

Copiez `custom_components/swde` dans le dossier `custom_components` de votre
configuration, puis redémarrez.

### Ajouter un code postal

[![Ajouter l'intégration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=swde)

**Paramètres → Appareils et services → Ajouter une intégration → SWDE**, puis les
quatre chiffres. Recommencez pour chaque code postal à suivre.

## Entités

| Entité | Contenu |
|---|---|
| **Incident en cours** | allumé dès qu'un incident est en cours |
| **Nombre d'incidents** | compteur ; l'attribut `incidents` donne la liste complète |
| **Dernier incident** | titre du plus récent ; attributs `url` et `summary` |
| **Perturbation** | coupure d'eau, baisse de pression, eau colorée… |
| **Début**, **Fin prévue** | dates |
| **Localités**, **Rues** | lieux concernés |
| **Changement d'incident** | événement `new_incident` ou `resolved_incident` |
| **Dernière vérification** | dernière lecture réussie du site |
| **Erreur de lecture** | allumé tant que la dernière lecture a échoué ; cause en attribut |
| **Actualiser** | relit le site, au plus une fois toutes les cinq minutes |

## Être prévenu

[![Importer l'automatisation](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Freplicatorbe%2Fha-swde%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fswde%2Falerte_incident.yaml)

Choisissez l'entité **Changement d'incident**, puis vos actions. Ces variables sont
utilisables dans les messages :

| Variable | Exemple |
|---|---|
| `{{ titre }}` | 4960 Malmedy : Nos équipes réparent une fuite sur notre réseau d'eau |
| `{{ perturbation }}` | Coupure d'eau, Baisse de pression |
| `{{ debut }}`, `{{ fin }}` | 23/12 à 16:30 |
| `{{ lieu }}`, `{{ rues }}` | Malmedy |
| `{{ url }}` | lien vers la page de la SWDE |

Les incidents déjà en cours à l'installation ne déclenchent rien. Ensuite, chaque
incident est annoncé une seule fois, même après un redémarrage.

## Fonctionnement

- Une lecture toutes les 15 minutes par code postal (réglable, 15 au minimum), et
  au plus une par heure pour la page de chaque incident en cours.
- Un échec isolé garde l'état connu ; le site est relu une heure plus tard. Après
  trois échecs de suite, les entités deviennent indisponibles plutôt que
  d'afficher un « aucun incident » trompeur.
- **Heures** : les pages d'incident de swde.be étiquettent « UTC » des heures
  belges. L'intégration s'en aperçoit et corrige ; sans cela, la fin prévue serait
  décalée d'une heure en hiver et de deux en été.

## Limites

- La SWDE ne publie pas d'API : si le site change de forme, la lecture échoue et
  l'entité **Erreur de lecture** s'allume.
- La recherche porte sur le code postal de l'incident. Une panne enregistrée sous
  le code voisin n'apparaît pas : ajoutez-le aussi au besoin.
- Les chantiers de longue durée ne sont pas repris, seulement les incidents.
- Toute la Wallonie n'est pas desservie par la SWDE.

## Développement

```bash
uv run --python 3.14 --group test pytest
uv run --python 3.14 --group test ruff check .
```

La même surveillance existe pour Jeedom :
[jeedom-plugin-swdebe](https://github.com/replicatorbe/jeedom-plugin-swdebe).

## English

Water outages, pressure drops and water quality incidents published by **SWDE**, the
Walloon water company (Belgium), as Home Assistant entities. Install through HACS as a
custom repository, add the integration and enter a Belgian postcode. An event entity
reports `new_incident` and `resolved_incident`, and a blueprint is included. Entities and
settings are translated into English. Independent project, not affiliated with SWDE.

## Licence

[AGPL-3.0](LICENSE)
