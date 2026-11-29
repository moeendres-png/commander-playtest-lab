"use strict";
// What a recorded game is called on the pages (Issue #1662): a simulated game, a game a human
// played, or a game whose origin is not known. Pure helpers: no network, no DOM, no rules. The
// value comes from the server (`cohort` and `played_seats` of /api/games, /api/games/{id} and
// /api/play/{id}, `table_size` of the last two, all read from the game log header); nothing is
// derived from other fields here.
// A missing or unrecognised value is "unknown" and is never worded as a simulation.
const StudioCohort = (() => {
  const SIMULATED = "SIMULATED_RESULT";
  const PLAYED = "PLAYED_GAME";
  const UNKNOWN = "UNKNOWN";

  // The list mark is shown on the German SIMULATE list and, in the game drop-down, on the English
  // PLAY page: one string table per language. This file stays pure (no DOM): the caller names the
  // language, mark(record, "en"); without it the German table applies.
  const GERMAN_MARK = {
    seat: (number) => `Sitz ${number}`,
    played: "gespielt (Mensch)",
    playedTitle: (seatList) => `${seatList ? `Mensch an ${seatList}. ` : ""}Von einem Menschen gespielt (PLAYED_GAME): keine Simulation, in keiner Simulationszahl.`,
    unknown: "Herkunft unbekannt",
    unknownTitle: "Das Spielprotokoll sagt nicht lesbar, ob diese Partie simuliert oder gespielt wurde; sie zählt in keiner Simulationszahl."
  };
  // ---- English texts (lang="en") ----
  const ENGLISH_MARK = {
    seat: (number) => `Seat ${number}`,
    played: "played (Human)",
    playedTitle: (seatList) => `${seatList ? `Human at ${seatList}. ` : ""}Played by a human (PLAYED_GAME): not a simulation, in no simulation figure.`,
    unknown: "Origin unknown",
    unknownTitle: "The game log does not say readably whether this game was simulated or played; it counts in no simulation figure."
  };
  // ---- end English texts ----
  const markTexts = (language) => (language === "en" ? ENGLISH_MARK : GERMAN_MARK);
  const seatName = (seat) => `Sitz ${seat + 1}`;
  // The pill is only ever shown on the English PLAY page, whatever the page language says.
  const playSeatName = (seat) => `Seat ${seat + 1}`;

  // The 0-based seat numbers the server named, in order, each once; anything else is dropped.
  function playedSeats(record) {
    const raw = record && Array.isArray(record.played_seats) ? record.played_seats : [];
    return [...new Set(raw.filter((seat) => Number.isInteger(seat) && seat >= 0))].sort((a, b) => a - b);
  }

  // The table size the server read from the header (#1661): an integer of 2 or more, else null.
  // A 4-, 5- and 6-seat game are three cohorts of the evaluation; an unknown size adds nothing.
  function tableSize(record) {
    const value = record ? record.table_size : null;
    return Number.isInteger(value) && value >= 2 ? value : null;
  }
  const seatsText = (record) => {
    const size = tableSize(record);
    return size === null ? "" : `, ${size} seats`;
  };

  // The cohort the server reported; anything but the two named cohorts is UNKNOWN.
  function cohortOf(record) {
    const value = record ? record.cohort : null;
    return value === SIMULATED || value === PLAYED ? value : UNKNOWN;
  }

  // The pill in the header of the Partie page (English: only the PLAY page shows it). record: a game record of the server, or null while
  // no game is open or its record has not arrived yet (then the wording claims nothing).
  function pill(record) {
    if (!record) {
      return {
        cohort: null,
        cls: "pill",
        text: "Origin not known yet",
        title: "Whether this game was simulated or played by a human is recorded in the game log; it is not loaded yet."
      };
    }
    const cohort = cohortOf(record);
    if (cohort === PLAYED) {
      const seats = playedSeats(record);
      const where = seats.length ? `Human at ${seats.map(playSeatName).join(", ")}` : "Human";
      return {
        cohort,
        cls: "pill good",
        text: `played (${where}${seatsText(record)}), counts in no simulation figure`,
        title: "A game played by a human (PLAYED_GAME): not a simulation, never part of a simulation figure, a card evaluation or a deck comparison. It shows what happened in this game."
      };
    }
    if (cohort === SIMULATED) {
      return {
        cohort,
        cls: "pill warn",
        text: `simulated (AI on all seats${seatsText(record)})`,
        title: `A single simulated game: one seed, AI on all seats${tableSize(record) === null ? "" : `, table of ${tableSize(record)} seats (its own cohort, never added to another table size)`}. It shows what happened in this game, not how strong a deck is.`
      };
    }
    return {
      cohort,
      cls: "pill warn",
      text: "Origin unknown, not counted as a simulation",
      title: "The game log does not say readably whether this game was simulated or played by a human. It counts neither as a simulation nor as a played game."
    };
  }

  // The mark in a list of single games: null for a simulated game (nothing to add), a short text
  // for a game a human played and for one whose origin is not known.
  function mark(record, language) {
    const cohort = cohortOf(record);
    if (cohort === SIMULATED) return null;
    const T = markTexts(language);
    const markSeat = (seat) => T.seat(seat + 1);
    if (cohort === PLAYED) {
      const seats = playedSeats(record);
      return {
        cohort,
        text: T.played,
        title: T.playedTitle(seats.map(markSeat).join(", "))
      };
    }
    return {
      cohort,
      text: T.unknown,
      title: T.unknownTitle
    };
  }

  return { SIMULATED, PLAYED, UNKNOWN, cohortOf, playedSeats, tableSize, pill, mark };
})();
if (typeof module !== "undefined") module.exports = StudioCohort;
