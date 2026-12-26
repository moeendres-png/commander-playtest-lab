"""Display-only TAM walker fit; no ordering, collection, price or imported guide effects."""

# ruff: noqa: RUF001 (loyalty costs are printed with the real minus sign)

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TypedDict

# Independently checked against the public Scryfall paper/Commander walker
# census from 2026-12-12 00:27 UTC. Store rules fingerprints, not source excerpts.
# Derived from reviewed public research packet SHA-256:
# 8772b44893c68f01de7200ceec32f0b5771adf5c4826e0935a4fa9f23d75b9ea
_REVIEWED_ON = "2026-12-12"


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


def _record(
    *,
    oracle_id: str,
    name: str,
    oracle_sha256: str,
    first_compare: bool,
    benefit_en: str,
    benefit_de: str,
    limit_en: str,
    limit_de: str,
    source_title: str,
    source_url: str,
    source_checked_on: str,
    source_kind: str,
    mechanics_url: str,
) -> _Record:
    fit: WalkerFit = {
        "first_compare": first_compare,
        "benefit_en": benefit_en,
        "benefit_de": benefit_de,
        "limit_en": limit_en,
        "limit_de": limit_de,
        "source_title": source_title,
        "source_url": source_url,
        "source_checked_on": source_checked_on,
        "source_kind": source_kind,
        "mechanics_url": mechanics_url,
        "reviewed_on": _REVIEWED_ON,
    }
    return _Record(oracle_id, name, oracle_sha256, fit)


_RECORDS = (
    _record(
        oracle_id="89a6e876-0b00-4671-9652-766fd7ef9bf2",
        name="The Theorist, Jace Beleren",
        oracle_sha256="bbea6e823f281ee5c787c7da929d044ffbad11d0b654107973f34ad85feb1f1a",
        first_compare=True,
        benefit_en=(
            "Draws a card in each opposing draw step it sees. Its −2 can bounce up to "
            "one artifact or creature per opponent; +1 makes a blocker."
        ),
        benefit_de=(
            "Zieht in jedem erreichten gegnerischen Ziehsegment eine Karte; −2 kann "
            "je Gegner bis zu ein Artefakt oder eine Kreatur zurückschicken. +1 baut "
            "einen Blocker."
        ),
        limit_en=(
            "At a full eight-seat table there are up to seven opposing draw steps per "
            "round if all players and Jace remain. Bouncing a permanent does not "
            "remove it permanently."
        ),
        limit_de=(
            "In einer vollen Acht-Personen-Runde sind bis zu sieben gegnerische "
            "Ziehsegmente pro Umlauf möglich, wenn alle im Spiel bleiben und Jace "
            "liegen bleibt. Rückgabe ist keine dauerhafte Entfernung."
        ),
        source_title="F.R.I.E.N.D.S. — Superfriends Tam",
        source_url="https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",
        source_checked_on="2026-12-12",
        source_kind="contextual",
        mechanics_url="https://magic.wizards.com/en/news/feature/reality-fracture-release-notes",
    ),
    _record(
        oracle_id="8dfa789d-ae1c-4f18-a55c-f49a363a5e33",
        name="Chandra, Legacy of Fire",
        oracle_sha256="b78adada7ac18e8aa6be67ad11ccc318b182f884ba2a7192eef372a33d863b11",
        first_compare=True,
        benefit_en=(
            "Her end step burn hits every opponent and grows with your walker board. "
            "The +1 makes red mana per walker. The 0 spends spare loyalty for cards "
            "you may play through the end of this turn at normal timing."
        ),
        benefit_de=(
            "Schaden an allen Gegnern im eigenen Endsegment wächst mit der Zahl "
            "eigener Walker. +1 produziert rotes Mana pro Walker. Mit 0 kannst du für "
            "entfernte Loyalität Karten bis Zugende zu den üblichen Zeiten spielen."
        ),
        limit_en=(
            "Needs a walker board and your end step. Red mana does not pay the "
            "different colors in Tam's activation. Large-table scaling is "
            "rules-based, not measured."
        ),
        limit_de=(
            "Braucht ein vorhandenes Board und das Endsegment. Rotes Mana bezahlt "
            "nicht die verschiedenfarbigen Symbole in Tams Aktivierung. Sehr gut "
            "gegen mehrere Gegner, keine Spielmessung."
        ),
        source_title="F.R.I.E.N.D.S. — Superfriends Tam",
        source_url="https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",
        source_checked_on="2026-12-12",
        source_kind="positive",
        mechanics_url="https://magic.wizards.com/en/news/feature/commander-masters-release-notes",
    ),
    _record(
        oracle_id="7e5a7a1d-dcfb-4ab8-b773-f521cb4d3fa6",
        name="Commodore Guff",
        oracle_sha256="5e57cef1adad5df51a498b7b52b85acad0b9877f6c99bd355dca2ea2c10f1264",
        first_compare=True,
        benefit_en=(
            "Guff's −3 refills your hand and hits each opponent based on your walker "
            "count, including Guff if he remains. On your end step another walker "
            "gains loyalty."
        ),
        benefit_de=(
            "−3 füllt die Hand und trifft jeden Gegner, jeweils nach der Zahl eigener "
            "Walker einschließlich Guff, sofern er noch liegt. Das eigene Endsegment "
            "gibt einem anderen Walker Loyalität."
        ),
        limit_en=(
            "The Wizard from +1 makes mana only for walker spells. It cannot pay for "
            "Tam or Tam's activation. The −3 is small on an empty board."
        ),
        limit_de=(
            "Wizard-Mana aus +1 ist nur für Walker-Zauber, nicht für Tam oder dessen "
            "Aktivierung. Auf leerem Board bleibt −3 klein."
        ),
        source_title="Tam, the Possibility — Five-Color Superfriends OP",
        source_url="https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",
        source_checked_on="2026-12-12",
        source_kind="contextual",
        mechanics_url="https://magic.wizards.com/en/news/feature/commander-masters-release-notes",
    ),
    _record(
        oracle_id="f2f165b6-ef0a-42ad-9352-ba68be8248b0",
        name="Teferi, Hero of Dominaria",
        oracle_sha256="eae94d674531898e5f5d3d6d4e88f37eeb3b793f8a2cd91cd79eac5fc36aae8a",
        first_compare=True,
        benefit_en=(
            "The +1 yields a card and untaps up to two lands at the next end step. "
            "The −3 buries a troublesome nonland permanent in its owner's library."
        ),
        benefit_de=(
            "Zieht mit +1 netto eine Karte und enttappt bis zu zwei Länder erst zum "
            "nächsten Endsegment; −3 steckt ein störendes Nichtland-Permanent tief in "
            "seine Bibliothek."
        ),
        limit_en=(
            "Costs five mana before Tam discounts it, including white and blue. The "
            "removal has one target and the untap does not provide immediate "
            "main-phase mana."
        ),
        limit_de=(
            "Fünf Mana, inklusive Blau und Weiß, bevor Tam Rabatt gewährt. Eine "
            "Antwort trifft nur ein Ziel; das Enttappen gibt kein sofortiges "
            "Hauptphasenmana."
        ),
        source_title="Tam, the Possibility — Five-Color Superfriends OP",
        source_url="https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",
        source_checked_on="2026-12-12",
        source_kind="contextual",
        mechanics_url="https://scryfall.com/card/dom/207/teferi-hero-of-dominaria",
    ),
    _record(
        oracle_id="0efb0d7e-dea0-4817-a243-15066e9ef333",
        name="Grist, the Hunger Tide",
        oracle_sha256="66c9bfe4247ad66a88c6e4ec25fe0d0ada47d9811175011f714d0f57fac092fa",
        first_compare=True,
        benefit_en=(
            "The +1 builds Insect material; −2 trades your creature for removal of a "
            "creature or walker. The −5 makes each opponent lose life."
        ),
        benefit_de=(
            "+1 bringt ein Insekt als Material; mit −2 lässt sich ein eigenes Wesen "
            "in Entfernung für eine Kreatur oder einen Walker tauschen. −5 lässt "
            "jeden Gegner Leben verlieren."
        ),
        limit_en=(
            "The removal needs a creature to sacrifice. The −5 depends on creature "
            "cards in your graveyard; don't force a graveyard win plan."
        ),
        limit_de=(
            "Für −2 braucht man ein Opfertier; das −5 hängt von Kreaturenkarten im "
            "eigenen Friedhof ab. Nicht um einen Friedhofsabschluss erzwingen."
        ),
        source_title="Spark Summit — Tam, the Possibility",
        source_url="https://turnzerohq.com/precon-plus/tam-the-possibility",
        source_checked_on="2026-12-12",
        source_kind="positive",
        mechanics_url="https://magic.wizards.com/en/news/feature/modern-horizons-2-release-notes-2021-06-04",
    ),
    _record(
        oracle_id="e802fb53-7cf5-46bc-8a0b-f99cf5c20f74",
        name="Teferi, Master of Time",
        oracle_sha256="48b17cce55a996aa770f691f30f84f58946271ee52b496a30013bb67f9054125",
        first_compare=False,
        benefit_en=(
            "Can filter or phase out an opposing creature on other players' turns as "
            "well as your own. More opposing turns can mean more choices and loyalty."
        ),
        benefit_de=(
            "Kann in jedem Spielerzug filtern oder eine fremde Kreatur ausphasen. Mit "
            "vielen Gegnerzügen gibt es mehr Gelegenheiten und Loyalitätszuwachs."
        ),
        limit_en=(
            "Drawing then discarding is not net card advantage. Phasing out is "
            "temporary and costs loyalty. No extra-turn main plan assumed."
        ),
        limit_de=(
            "Ziehen und abwerfen ist kein Netto-Kartenvorteil; Ausphasen ist temporär "
            "und kostet Loyalität. Keine Extrazüge als Primärplan einpreisen."
        ),
        source_title="Tam, the Possibility — Five-Color Superfriends OP",
        source_url="https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",
        source_checked_on="2026-12-12",
        source_kind="contextual",
        mechanics_url="https://magic.wizards.com/en/news/feature/core-set-2021-and-jumpstart-release-notes-2020-06-20",
    ),
    _record(
        oracle_id="4566fb92-448e-4b3f-9045-9d74323c35d1",
        name="Wrenn and Realmbreaker",
        oracle_sha256="b4b1af6f0bfd8ffcbeaee7b55d979662d456672cfecdca2ae4b0e84c6aba86bc",
        first_compare=True,
        benefit_en=(
            "Your lands can each tap for any color. This pays for Tam's five-color "
            "activation, not just for walker spells."
        ),
        benefit_de=(
            "Eigene Länder können für jede Farbe tappen; das hilft tatsächlich bei "
            "Tams WUBRG und nicht nur beim Zaubern von Planeswalkern."
        ),
        limit_en=(
            "Requires two green mana to cast. An animated land can die to a creature "
            "wipe, and a single land still makes only one mana per tap here."
        ),
        limit_de=(
            "Er braucht zum Ausspielen schon zwei grüne Mana. Der animierte "
            "Landblocker kann als Kreatur in einem Wipe verloren gehen; eine "
            "Manaquelle ist nicht fünf."
        ),
        source_title="Tam, the Possibility — Five-Color Superfriends OP",
        source_url="https://archidekt.com/decks/27231274/tam_the_possibility_fivecolor_superfriends_op",
        source_checked_on="2026-12-12",
        source_kind="contextual",
        mechanics_url="https://magic.wizards.com/en/news/feature/march-of-the-machine-release-notes",
    ),
    _record(
        oracle_id="12cc800c-c7be-4811-8207-fd01a99cc892",
        name="Chandra, Torch of Defiance",
        oracle_sha256="5650b4974341d8ad20359f78402a86df125d9b7707b782b08afcd00317f8f1a1",
        first_compare=False,
        benefit_en=(
            "The first +1 lets you cast the exiled nonland card immediately during "
            "resolution. If you don't cast it, each opponent takes 2 damage. The "
            "other +1 gives two red mana, and −3 answers a creature."
        ),
        benefit_de=(
            "Beim ersten +1 kannst du die ins Exil geschickte Nichtlandkarte sofort "
            "bei Verrechnung wirken. Wirkst du sie nicht, erleidet jeder Gegner 2 "
            "Schaden. Das andere +1 erzeugt {R}{R}, −3 beantwortet eine Kreatur."
        ),
        limit_en=(
            "Card-type timing is bypassed, but costs and explicit restrictions still "
            "apply. No later cast or land play. Red mana does not fix the other "
            "colors; multiple Chandras still count as one type."
        ),
        limit_de=(
            "Das kartentypübliche Timing gilt hier nicht, Kosten und ausdrückliche "
            "Einschränkungen aber schon. Nicht später wirken und keine Länder "
            "spielen. Rot ersetzt keine weiteren Farben; doppelte Chandras zählen für "
            "Tam nur einmal."
        ),
        source_title="F.R.I.E.N.D.S. — Superfriends Tam",
        source_url="https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",
        source_checked_on="2026-12-12",
        source_kind="positive",
        mechanics_url="https://magic.wizards.com/en/news/feature/kaladesh-release-notes-2016-09-16",
    ),
    _record(
        oracle_id="67dbc5dd-6d05-43e7-83f7-70e10eb54807",
        name="Sarkhan the Masterless",
        oracle_sha256="176c90d5acc6e638fcd85e01e751b8006ee79ae3a66c2506aeaa22eb42bcb857",
        first_compare=False,
        benefit_en=(
            "Turns established walkers into flying attackers so an existing board can "
            "close the game through combat. He can also make his own Dragon."
        ),
        benefit_de=(
            "Kann ältere Walker in fliegende Angreifer verwandeln und so einen "
            "aufgebauten Vorsprung auf gewöhnlichem Kampfweg verwerten. Kann auch "
            "einen einzelnen Drachen erzeugen."
        ),
        limit_en=(
            "Four damage per attacker is not an automatic eight-seat win. Fresh "
            "walkers can't attack without haste. Activate Tam first if you need their "
            "walker types."
        ),
        limit_de=(
            "Vier Schadenspunkte pro wandelndem Angreifer sind kein automatischer "
            "Acht-Spieler-Sieg; frisch kontrollierte Walker greifen nicht ohne Eile "
            "an. Erst Tam aktivieren, bevor die Walker ihre Walker-Typen als Drachen "
            "verlieren."
        ),
        source_title="The Possibility Engine",
        source_url="https://archidekt.com/decks/26579498/tam_the_possibility_engine",
        source_checked_on="2026-12-11",
        source_kind="reuse",
        mechanics_url="https://magic.wizards.com/en/news/feature/war-spark-release-notes-2019-04-19",
    ),
    _record(
        oracle_id="9cf99129-f51a-4418-a8cc-8ca2992b17fa",
        name="Tamiyo, Field Researcher",
        oracle_sha256="2b6ba97ce9d620b2690f311c470ef13946d2ae35440f3062dbf42e051e199bb3",
        first_compare=False,
        benefit_en=(
            "The +1 can mark opposing creatures. Combat damage from up to two chosen "
            "creatures before your next turn can yield cards. The −2 slows nonland "
            "permanents."
        ),
        benefit_de=(
            "+1 kann auch gegnerische Kreaturen markieren; weitere "
            "Kampfschadensereignisse der bis zu zwei Ziele bis zum eigenen nächsten "
            "Zug können Karten liefern. −2 gewinnt Tempo gegen Nichtland-Permanents."
        ),
        limit_en=(
            "More opponents help only if the chosen creatures deal combat damage. "
            "Three colored pips are demanding; the ultimate is not required."
        ),
        limit_de=(
            "Die zusätzlichen Gegner helfen nur, wenn die gewählten Kreaturen "
            "tatsächlich Kampfschaden machen. Drei Farbpips drücken die frühe "
            "Spielbarkeit; Ultimate nicht als Voraussetzung werten."
        ),
        source_title="F.R.I.E.N.D.S. — Superfriends Tam",
        source_url="https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",
        source_checked_on="2026-12-12",
        source_kind="conditional",
        mechanics_url="https://magic.wizards.com/en/news/feature/innistrad-remastered-release-notes",
    ),
    _record(
        oracle_id="5e958212-6a5b-4288-8d31-f1572619d7dc",
        name="Liliana, Dreadhorde General",
        oracle_sha256="da0ef4d5571985991ed0d96357350f70837fb26886b3cb0fecea01338b5c6401",
        first_compare=False,
        benefit_en=(
            "Creates its own materials with +1 and draws when your creatures die. The "
            "−4 asks every player to sacrifice two creatures."
        ),
        benefit_de=(
            "Produziert mit +1 eigenes Material und zieht, wenn eigene Kreaturen "
            "sterben. −4 lässt jeden Spieler zwei Kreaturen opfern; hilft besonders, "
            "wenn Töten nicht die beste Antwort ist."
        ),
        limit_en=(
            "Costs six mana and refills little without creatures. The sacrifice "
            "affects you too, and opponents choose what they give up."
        ),
        limit_de=(
            "Sechs Mana und ohne Bodies wenig unmittelbarer Nachschub. Der "
            "Massenopfer-Modus trifft auch die eigene Seite und Gegner entscheiden, "
            "welche Kreaturen sie opfern."
        ),
        source_title="F.R.I.E.N.D.S. — Superfriends Tam",
        source_url="https://archidekt.com/decks/26495455/friends_superfriends_tam_the_possibility_pl8_deck_tech",
        source_checked_on="2026-12-12",
        source_kind="conditional",
        mechanics_url="https://magic.wizards.com/en/news/feature/war-spark-release-notes-2019-04-19",
    ),
    _record(
        oracle_id="51eae7ff-fed9-4afe-8053-7690379449dd",
        name="Gideon, Ally of Zendikar",
        oracle_sha256="5b656bbc2dbf12ff777a2d478ed53f872c9d1bf44ebed6e8cafa10ffea753618",
        first_compare=False,
        benefit_en=(
            "The 0 makes a 2/2 Knight immediately. The −4 can turn starting loyalty "
            "into a permanent anthem for an established token board."
        ),
        benefit_de=(
            "0 erzeugt sofort einen 2/2-Ritter; −4 kann bei normalem Einstand ein "
            "dauerhaftes Anthem-Emblem für eine vorhandene Tokenarmee liefern."
        ),
        limit_en=(
            "Double white. Using the emblem right away normally spends all of "
            "Gideon's starting loyalty and costs you his walker type."
        ),
        limit_de=(
            "Doppelweiß; das sofortige Emblem verbraucht alle Startloyalitätsmarken "
            "und damit normalerweise Gideon als Walker-Typ. Nicht automatisch besser "
            "als ein andersartiger Walker."
        ),
        source_title="Spark Summit — Tam, the Possibility",
        source_url="https://turnzerohq.com/precon-plus/tam-the-possibility",
        source_checked_on="2026-12-12",
        source_kind="positive",
        mechanics_url="https://scryfall.com/card/bfz/29/gideon-ally-of-zendikar",
    ),
    _record(
        oracle_id="7b2a600b-d6c8-45ff-a7fc-06105d27111f",
        name="Chandra, Awakened Inferno",
        oracle_sha256="3061519dd4854644ce25c61772b48e91cb1a67d2286f64aae755daeed936abc7",
        first_compare=False,
        benefit_en=(
            "A six-mana uncounterable walker. The +2 applies lasting pressure to each "
            "opponent; −3 can clear small non-Elementals."
        ),
        benefit_de=(
            "Unkonterbarer Sechs-Mana-Walker; +2 baut dauerhaften Druck pro Gegner "
            "auf, −3 räumt viele kleine Nicht-Elementare."
        ),
        limit_en=(
            "Emblems can make you the table's target; the sweep can hurt your own "
            "creatures and misses larger ones. Compare it as an explicit plan B."
        ),
        limit_de=(
            "Embleme machen die Runde für alle politisch heiß; der Sweep trifft auch "
            "eigene Nicht-Elementare und ist bei großen Kreaturen zu klein. Erst als "
            "transparenter Plan B vergleichen."
        ),
        source_title="Tam, the Possibility Bracket 3 Commander Deck Guide",
        source_url="https://draftsim.com/tam-the-possibility-edh-deck/",
        source_checked_on="2026-12-11",
        source_kind="reuse",
        mechanics_url="https://magic.wizards.com/en/news/feature/core-set-2020-release-notes-2019-06-25",
    ),
)
_BY_ID = {record.oracle_id: record for record in _RECORDS}


def priority_ids() -> tuple[str, ...]:
    return tuple(record.oracle_id for record in _BY_ID.values() if record.fit["first_compare"])


def for_card(oracle_id: str, name: str, oracle_text: str) -> WalkerFit | None:
    record = _BY_ID.get(oracle_id)
    if record is None or record.name != name or record.oracle_sha256 != _fingerprint(oracle_text):
        return None
    return record.fit.copy()
