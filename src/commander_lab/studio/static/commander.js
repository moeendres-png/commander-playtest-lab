"use strict";
// Commander Studio: the commander whose deck the pages offer first when nothing else was chosen.
// Results are bound to one commander on the server; the pages always name it.

const StudioCommander = (() => {
  return { current: new URLSearchParams(location.search).get("commander") || "Chulane, Teller of Tales" };
})();
