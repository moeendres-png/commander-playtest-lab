"""Display-only TAM walker fit; no ordering, collection, price or imported guide effects."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from typing import TypedDict

from . import tam_finder_evidence as evidence

# Independently checked against the public Scryfall paper/Commander walker
# census from 2026-12-12 00:27 UTC. Store rules fingerprints, not source excerpts.
# Derived from reviewed public research packet SHA-256:
# 8772b44893c68f01de7200ceec32f0b5771adf5c4826e0935a4fa9f23d75b9ea
_REVIEWED_ON = "2026-12-12"
_PACKET_DIGEST = "518efcaff756c6223aac06c177f0b55281718e8f37e8ef6c0bc1b517ae859375"
_PACKET = (
    "[\n"
    "  [\n"
    '    "89a6e876-0b00-4671-9652-766fd7ef9bf2",\n'
    '    "The Theorist, Jace Beleren",\n'
    '    "bbea6e823f281ee5c787c7da929d044ffbad11d0b654107973f34ad85feb1f1a",\n'
    "    true,\n"
    '    "Draws a card in each opposing draw step it sees. Its \\u22122 can bounce up to one artifact or creature per opponent; +1 makes a blocker.",\n'
    '    "Zieht in jedem erreichten gegnerischen Ziehsegment eine Karte; \\u22122 kann je Gegner bis zu ein Artefakt oder eine Kreatur zur\\u00fcckschicken. +1 baut einen Blocker.",\n'
    '    "At a full eight-seat table there are up to seven opposing draw steps per round if all players and Jace remain. Bouncing a permanent does not remove it permanently.",\n'
    '    "In einer vollen Acht-Personen-Runde sind bis zu sieben gegnerische Ziehsegmente pro Umlauf m\\u00f6glich, wenn alle im Spiel bleiben und Jace liegen bleibt. R\\u00fcckgabe ist keine dauerhafte Entfernung.",\n'
    '    "F.R.I.E.N.D.S. \\u2014 Superfriends Tam",\n'
    '    "https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",\n'
    '    "2026-12-12",\n'
    '    "contextual",\n'
    '    "https://magic.wizards.com/en/news/feature/reality-fracture-release-notes"\n'
    "  ],\n"
    "  [\n"
    '    "8dfa789d-ae1c-4f18-a55c-f49a363a5e33",\n'
    '    "Chandra, Legacy of Fire",\n'
    '    "b78adada7ac18e8aa6be67ad11ccc318b182f884ba2a7192eef372a33d863b11",\n'
    "    true,\n"
    '    "Her end step burn hits every opponent and grows with your walker board. The +1 makes red mana per walker. The 0 spends spare loyalty for cards you may play through the end of this turn at normal timing.",\n'
    '    "Schaden an allen Gegnern im eigenen Endsegment w\\u00e4chst mit der Zahl eigener Walker. +1 produziert rotes Mana pro Walker. Mit 0 kannst du f\\u00fcr entfernte Loyalit\\u00e4t Karten bis Zugende zu den \\u00fcblichen Zeiten spielen.",\n'
    '    "Needs a walker board and your end step. Red mana does not pay the different colors in Tam\'s activation. Large-table scaling is rules-based, not measured.",\n'
    '    "Braucht ein vorhandenes Board und das Endsegment. Rotes Mana bezahlt nicht die verschiedenfarbigen Symbole in Tams Aktivierung. Sehr gut gegen mehrere Gegner, keine Spielmessung.",\n'
    '    "F.R.I.E.N.D.S. \\u2014 Superfriends Tam",\n'
    '    "https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",\n'
    '    "2026-12-12",\n'
    '    "positive",\n'
    '    "https://magic.wizards.com/en/news/feature/commander-masters-release-notes"\n'
    "  ],\n"
    "  [\n"
    '    "7e5a7a1d-dcfb-4ab8-b773-f521cb4d3fa6",\n'
    '    "Commodore Guff",\n'
    '    "5e57cef1adad5df51a498b7b52b85acad0b9877f6c99bd355dca2ea2c10f1264",\n'
    "    true,\n"
    '    "Guff\'s \\u22123 refills your hand and hits each opponent based on your walker count, including Guff if he remains. On your end step another walker gains loyalty.",\n'
    '    "\\u22123 f\\u00fcllt die Hand und trifft jeden Gegner, jeweils nach der Zahl eigener Walker einschlie\\u00dflich Guff, sofern er noch liegt. Das eigene Endsegment gibt einem anderen Walker Loyalit\\u00e4t.",\n'
    '    "The Wizard from +1 makes mana only for walker spells. It cannot pay for Tam or Tam\'s activation. The \\u22123 is small on an empty board.",\n'
    '    "Wizard-Mana aus +1 ist nur f\\u00fcr Walker-Zauber, nicht f\\u00fcr Tam oder dessen Aktivierung. Auf leerem Board bleibt \\u22123 klein.",\n'
    '    "Tam, the Possibility \\u2014 Five-Color Superfriends OP",\n'
    '    "https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",\n'
    '    "2026-12-12",\n'
    '    "contextual",\n'
    '    "https://magic.wizards.com/en/news/feature/commander-masters-release-notes"\n'
    "  ],\n"
    "  [\n"
    '    "f2f165b6-ef0a-42ad-9352-ba68be8248b0",\n'
    '    "Teferi, Hero of Dominaria",\n'
    '    "eae94d674531898e5f5d3d6d4e88f37eeb3b793f8a2cd91cd79eac5fc36aae8a",\n'
    "    true,\n"
    '    "The +1 yields a card and untaps up to two lands at the next end step. The \\u22123 buries a troublesome nonland permanent in its owner\'s library.",\n'
    '    "Zieht mit +1 netto eine Karte und enttappt bis zu zwei L\\u00e4nder erst zum n\\u00e4chsten Endsegment; \\u22123 steckt ein st\\u00f6rendes Nichtland-Permanent tief in seine Bibliothek.",\n'
    '    "Costs five mana before Tam discounts it, including white and blue. The removal has one target and the untap does not provide immediate main-phase mana.",\n'
    '    "F\\u00fcnf Mana, inklusive Blau und Wei\\u00df, bevor Tam Rabatt gew\\u00e4hrt. Eine Antwort trifft nur ein Ziel; das Enttappen gibt kein sofortiges Hauptphasenmana.",\n'
    '    "Tam, the Possibility \\u2014 Five-Color Superfriends OP",\n'
    '    "https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",\n'
    '    "2026-12-12",\n'
    '    "contextual",\n'
    '    "https://scryfall.com/card/dom/207/teferi-hero-of-dominaria"\n'
    "  ],\n"
    "  [\n"
    '    "0efb0d7e-dea0-4817-a243-15066e9ef333",\n'
    '    "Grist, the Hunger Tide",\n'
    '    "66c9bfe4247ad66a88c6e4ec25fe0d0ada47d9811175011f714d0f57fac092fa",\n'
    "    true,\n"
    '    "The +1 builds Insect material; \\u22122 trades your creature for removal of a creature or walker. The \\u22125 makes each opponent lose life.",\n'
    '    "+1 bringt ein Insekt als Material; mit \\u22122 l\\u00e4sst sich ein eigenes Wesen in Entfernung f\\u00fcr eine Kreatur oder einen Walker tauschen. \\u22125 l\\u00e4sst jeden Gegner Leben verlieren.",\n'
    '    "The removal needs a creature to sacrifice. The \\u22125 depends on creature cards in your graveyard; don\'t force a graveyard win plan.",\n'
    '    "F\\u00fcr \\u22122 braucht man ein Opfertier; das \\u22125 h\\u00e4ngt von Kreaturenkarten im eigenen Friedhof ab. Nicht um einen Friedhofsabschluss erzwingen.",\n'
    '    "Spark Summit \\u2014 Tam, the Possibility",\n'
    '    "https://turnzerohq.com/precon-plus/tam-the-possibility",\n'
    '    "2026-12-12",\n'
    '    "positive",\n'
    '    "https://magic.wizards.com/en/news/feature/modern-horizons-2-release-notes-2021-06-04"\n'
    "  ],\n"
    "  [\n"
    '    "e802fb53-7cf5-46bc-8a0b-f99cf5c20f74",\n'
    '    "Teferi, Master of Time",\n'
    '    "48b17cce55a996aa770f691f30f84f58946271ee52b496a30013bb67f9054125",\n'
    "    false,\n"
    '    "Can filter or phase out an opposing creature on other players\' turns as well as your own. More opposing turns can mean more choices and loyalty.",\n'
    '    "Kann in jedem Spielerzug filtern oder eine fremde Kreatur ausphasen. Mit vielen Gegnerz\\u00fcgen gibt es mehr Gelegenheiten und Loyalit\\u00e4tszuwachs.",\n'
    '    "Drawing then discarding is not net card advantage. Phasing out is temporary and costs loyalty. No extra-turn main plan assumed.",\n'
    '    "Ziehen und abwerfen ist kein Netto-Kartenvorteil; Ausphasen ist tempor\\u00e4r und kostet Loyalit\\u00e4t. Keine Extraz\\u00fcge als Prim\\u00e4rplan einpreisen.",\n'
    '    "Tam, the Possibility \\u2014 Five-Color Superfriends OP",\n'
    '    "https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",\n'
    '    "2026-12-12",\n'
    '    "contextual",\n'
    '    "https://magic.wizards.com/en/news/feature/core-set-2021-and-jumpstart-release-notes-2020-06-20"\n'
    "  ],\n"
    "  [\n"
    '    "4566fb92-448e-4b3f-9045-9d74323c35d1",\n'
    '    "Wrenn and Realmbreaker",\n'
    '    "b4b1af6f0bfd8ffcbeaee7b55d979662d456672cfecdca2ae4b0e84c6aba86bc",\n'
    "    true,\n"
    '    "Your lands can each tap for any color. This pays for Tam\'s five-color activation, not just for walker spells.",\n'
    '    "Eigene L\\u00e4nder k\\u00f6nnen f\\u00fcr jede Farbe tappen; das hilft tats\\u00e4chlich bei Tams WUBRG und nicht nur beim Zaubern von Planeswalkern.",\n'
    '    "Requires two green mana to cast. An animated land can die to a creature wipe, and a single land still makes only one mana per tap here.",\n'
    '    "Er braucht zum Ausspielen schon zwei gr\\u00fcne Mana. Der animierte Landblocker kann als Kreatur in einem Wipe verloren gehen; eine Manaquelle ist nicht f\\u00fcnf.",\n'
    '    "Tam, the Possibility \\u2014 Five-Color Superfriends OP",\n'
    '    "https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",\n'
    '    "2026-12-12",\n'
    '    "contextual",\n'
    '    "https://magic.wizards.com/en/news/feature/march-of-the-machine-release-notes"\n'
    "  ],\n"
    "  [\n"
    '    "12cc800c-c7be-4811-8207-fd01a99cc892",\n'
    '    "Chandra, Torch of Defiance",\n'
    '    "5650b4974341d8ad20359f78402a86df125d9b7707b782b08afcd00317f8f1a1",\n'
    "    false,\n"
    '    "The first +1 lets you cast the exiled nonland card immediately during resolution. If you don\'t cast it, each opponent takes 2 damage. The other +1 gives two red mana, and \\u22123 answers a creature.",\n'
    '    "Beim ersten +1 kannst du die ins Exil geschickte Nichtlandkarte sofort bei Verrechnung wirken. Wirkst du sie nicht, erleidet jeder Gegner 2 Schaden. Das andere +1 erzeugt {R}{R}, \\u22123 beantwortet eine Kreatur.",\n'
    '    "Card-type timing is bypassed, but costs and explicit restrictions still apply. No later cast or land play. Red mana does not fix the other colors; multiple Chandras still count as one type.",\n'
    '    "Das kartentyp\\u00fcbliche Timing gilt hier nicht, Kosten und ausdr\\u00fcckliche Einschr\\u00e4nkungen aber schon. Nicht sp\\u00e4ter wirken und keine L\\u00e4nder spielen. Rot ersetzt keine weiteren Farben; doppelte Chandras z\\u00e4hlen f\\u00fcr Tam nur einmal.",\n'
    '    "F.R.I.E.N.D.S. \\u2014 Superfriends Tam",\n'
    '    "https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",\n'
    '    "2026-12-12",\n'
    '    "positive",\n'
    '    "https://magic.wizards.com/en/news/feature/kaladesh-release-notes-2016-09-16"\n'
    "  ],\n"
    "  [\n"
    '    "67dbc5dd-6d05-43e7-83f7-70e10eb54807",\n'
    '    "Sarkhan the Masterless",\n'
    '    "176c90d5acc6e638fcd85e01e751b8006ee79ae3a66c2506aeaa22eb42bcb857",\n'
    "    false,\n"
    '    "Turns established walkers into flying attackers so an existing board can close the game through combat. He can also make his own Dragon.",\n'
    '    "Kann \\u00e4ltere Walker in fliegende Angreifer verwandeln und so einen aufgebauten Vorsprung auf gew\\u00f6hnlichem Kampfweg verwerten. Kann auch einen einzelnen Drachen erzeugen.",\n'
    '    "Four damage per attacker is not an automatic eight-seat win. Fresh walkers can\'t attack without haste. Activate Tam first if you need their walker types.",\n'
    '    "Vier Schadenspunkte pro wandelndem Angreifer sind kein automatischer Acht-Spieler-Sieg; frisch kontrollierte Walker greifen nicht ohne Eile an. Erst Tam aktivieren, bevor die Walker ihre Walker-Typen als Drachen verlieren.",\n'
    '    "The Possibility Engine",\n'
    '    "https://archidekt.com/decks/26579498/tam_the_possibility_engine",\n'
    '    "2026-12-11",\n'
    '    "reuse",\n'
    '    "https://magic.wizards.com/en/news/feature/war-spark-release-notes-2019-04-19"\n'
    "  ],\n"
    "  [\n"
    '    "9cf99129-f51a-4418-a8cc-8ca2992b17fa",\n'
    '    "Tamiyo, Field Researcher",\n'
    '    "2b6ba97ce9d620b2690f311c470ef13946d2ae35440f3062dbf42e051e199bb3",\n'
    "    false,\n"
    '    "The +1 can mark opposing creatures. Combat damage from up to two chosen creatures before your next turn can yield cards. The \\u22122 slows nonland permanents.",\n'
    '    "+1 kann auch gegnerische Kreaturen markieren; weitere Kampfschadensereignisse der bis zu zwei Ziele bis zum eigenen n\\u00e4chsten Zug k\\u00f6nnen Karten liefern. \\u22122 gewinnt Tempo gegen Nichtland-Permanents.",\n'
    '    "More opponents help only if the chosen creatures deal combat damage. Three colored pips are demanding; the ultimate is not required.",\n'
    '    "Die zus\\u00e4tzlichen Gegner helfen nur, wenn die gew\\u00e4hlten Kreaturen tats\\u00e4chlich Kampfschaden machen. Drei Farbpips dr\\u00fccken die fr\\u00fche Spielbarkeit; Ultimate nicht als Voraussetzung werten.",\n'
    '    "F.R.I.E.N.D.S. \\u2014 Superfriends Tam",\n'
    '    "https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",\n'
    '    "2026-12-12",\n'
    '    "conditional",\n'
    '    "https://magic.wizards.com/en/news/feature/innistrad-remastered-release-notes"\n'
    "  ],\n"
    "  [\n"
    '    "5e958212-6a5b-4288-8d31-f1572619d7dc",\n'
    '    "Liliana, Dreadhorde General",\n'
    '    "da0ef4d5571985991ed0d96357350f70837fb26886b3cb0fecea01338b5c6401",\n'
    "    false,\n"
    '    "Creates its own materials with +1 and draws when your creatures die. The \\u22124 asks every player to sacrifice two creatures.",\n'
    '    "Produziert mit +1 eigenes Material und zieht, wenn eigene Kreaturen sterben. \\u22124 l\\u00e4sst jeden Spieler zwei Kreaturen opfern; hilft besonders, wenn T\\u00f6ten nicht die beste Antwort ist.",\n'
    '    "Costs six mana and refills little without creatures. The sacrifice affects you too, and opponents choose what they give up.",\n'
    '    "Sechs Mana und ohne Bodies wenig unmittelbarer Nachschub. Der Massenopfer-Modus trifft auch die eigene Seite und Gegner entscheiden, welche Kreaturen sie opfern.",\n'
    '    "F.R.I.E.N.D.S. \\u2014 Superfriends Tam",\n'
    '    "https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",\n'
    '    "2026-12-12",\n'
    '    "conditional",\n'
    '    "https://magic.wizards.com/en/news/feature/war-spark-release-notes-2019-04-19"\n'
    "  ],\n"
    "  [\n"
    '    "51eae7ff-fed9-4afe-8053-7690379449dd",\n'
    '    "Gideon, Ally of Zendikar",\n'
    '    "5b656bbc2dbf12ff777a2d478ed53f872c9d1bf44ebed6e8cafa10ffea753618",\n'
    "    false,\n"
    '    "The 0 makes a 2/2 Knight immediately. The \\u22124 can turn starting loyalty into a permanent anthem for an established token board.",\n'
    '    "0 erzeugt sofort einen 2/2-Ritter; \\u22124 kann bei normalem Einstand ein dauerhaftes Anthem-Emblem f\\u00fcr eine vorhandene Tokenarmee liefern.",\n'
    '    "Double white. Using the emblem right away normally spends all of Gideon\'s starting loyalty and costs you his walker type.",\n'
    '    "Doppelwei\\u00df; das sofortige Emblem verbraucht alle Startloyalit\\u00e4tsmarken und damit normalerweise Gideon als Walker-Typ. Nicht automatisch besser als ein andersartiger Walker.",\n'
    '    "Spark Summit \\u2014 Tam, the Possibility",\n'
    '    "https://turnzerohq.com/precon-plus/tam-the-possibility",\n'
    '    "2026-12-12",\n'
    '    "positive",\n'
    '    "https://scryfall.com/card/bfz/29/gideon-ally-of-zendikar"\n'
    "  ],\n"
    "  [\n"
    '    "7b2a600b-d6c8-45ff-a7fc-06105d27111f",\n'
    '    "Chandra, Awakened Inferno",\n'
    '    "3061519dd4854644ce25c61772b48e91cb1a67d2286f64aae755daeed936abc7",\n'
    "    false,\n"
    '    "A six-mana uncounterable walker. The +2 applies lasting pressure to each opponent; \\u22123 can clear small non-Elementals.",\n'
    '    "Unkonterbarer Sechs-Mana-Walker; +2 baut dauerhaften Druck pro Gegner auf, \\u22123 r\\u00e4umt viele kleine Nicht-Elementare.",\n'
    '    "Emblems can make you the table\'s target; the sweep can hurt your own creatures and misses larger ones. Compare it as an explicit plan B.",\n'
    '    "Embleme machen die Runde f\\u00fcr alle politisch hei\\u00df; der Sweep trifft auch eigene Nicht-Elementare und ist bei gro\\u00dfen Kreaturen zu klein. Erst als transparenter Plan B vergleichen.",\n'
    '    "Tam, the Possibility Bracket 3 Commander Deck Guide",\n'
    '    "https://draftsim.com/tam-the-possibility-edh-deck/",\n'
    '    "2026-12-11",\n'
    '    "reuse",\n'
    '    "https://magic.wizards.com/en/news/feature/core-set-2020-release-notes-2019-06-25"\n'
    "  ]\n"
    "]"
)
_SHA256 = re.compile(r"[0-9a-f]{64}")


class FitLink(TypedDict):
    oracle_id: str
    name: str


class WalkerFit(TypedDict):
    first_compare: bool
    benefit_en: str
    benefit_de: str
    limit_en: str
    limit_de: str
    source_title: str
    source_url: str
    source_checked_on: str
    source_kind: str
    mechanics_url: str
    reviewed_on: str


@dataclass(frozen=True, slots=True)
class _Record:
    oracle_id: str
    name: str
    oracle_sha256: str
    fit: WalkerFit


def _fingerprint(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _verified() -> dict[str, _Record]:
    if _fingerprint(_PACKET) != _PACKET_DIGEST:
        return {}
    try:
        rows = json.loads(_PACKET)
    except ValueError:
        return {}
    if not isinstance(rows, list) or len(rows) != 13:
        return {}
    result: dict[str, _Record] = {}
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 13
            or type(row[3]) is not bool
            or not all(isinstance(value, str) and value for value in row[:3] + row[4:])
        ):
            return {}
        (
            oid,
            name,
            digest,
            first,
            why_en,
            why_de,
            limit_en,
            limit_de,
            title,
            url,
            checked,
            kind,
            mechanics,
        ) = row
        if (
            oid in result
            or not evidence._ORACLE_ID.fullmatch(oid)
            or not _SHA256.fullmatch(digest)
            or kind not in ("positive", "conditional", "contextual", "reuse")
            or evidence._date(checked) != checked
            or not evidence._https(url)
            or not evidence._https(mechanics)
        ):
            return {}
        fit: WalkerFit = {
            "first_compare": first,
            "benefit_en": why_en,
            "benefit_de": why_de,
            "limit_en": limit_en,
            "limit_de": limit_de,
            "source_title": title,
            "source_url": url,
            "source_checked_on": checked,
            "source_kind": kind,
            "mechanics_url": mechanics,
            "reviewed_on": _REVIEWED_ON,
        }
        result[oid] = _Record(oid, name, digest, fit)
    if sum(record.fit["first_compare"] for record in result.values()) != 6:
        return {}
    return result


def priority_ids() -> tuple[str, ...]:
    return tuple(record.oracle_id for record in _verified().values() if record.fit["first_compare"])


def for_card(oracle_id: str, name: str, oracle_text: str) -> WalkerFit | None:
    record = _verified().get(oracle_id)
    if record is None or record.name != name or record.oracle_sha256 != _fingerprint(oracle_text):
        return None
    return record.fit.copy()
