"""English BUILD copy for the TAM purchase dialog, with synthetic local values only."""

from __future__ import annotations

import json

from commander_lab.studio import tam_prices
from tests.unit.test_studio_tam_cardmarket import _VIEW_DOM, _node


def test_tam_purchase_view_localizes_controls_provenance_and_failed_save() -> None:
    notices = json.dumps(
        {
            "notice": tam_prices.NOTICE,
            "rule": tam_prices.VALUE_RULE,
            "guide_notice": tam_prices.GUIDE_NOTICE,
            "cardmarket_notice": tam_prices.CARDMARKET_NOTICE,
        },
        ensure_ascii=False,
    )
    result = _node(
        _VIEW_DOM
        + f"\nconst notices = {notices};\n"
        + r"""
globalThis.StudioUI = {
  workspaceText: (en, de) => en,
  englishError: (error) => String(error.detail),
  germanError: (error) => String(error.detail),
};
const missing = [
  {card_id: 'a', name: 'Synthetische Karte', missing: 1},
  {card_id: 'b', name: 'B // C', missing: 1},
  {card_id: 'c', name: 'Missing from deck', missing: 1},
];
const answer = {
  ...notices,
  snapshot: {bulk_date: '2026-11-20', date_basis: 'Dateiname', imported_at: 'test import', stale: false},
  guide_snapshot: {
    guide_date: '2026-11-20', date_basis: 'angegeben', imported_at: 'test import',
    printings_known: 10, printings_matched: 8, name_mismatches: 1, name_check: true, stale: true,
  },
  cards: [
    {card_id: 'a', name: 'Synthetische Karte', status: 'value', eur_cents: 500, finish: 'nonfoil',
      printing: 'TEST 1', guide: {low_cents: 200, low_finish: 'foil'},
      entered: {eur_cents: 100, price_date: '2026-10-01', filter_code: 'DE/EX/alle', stale: true}},
    {card_id: 'b', name: 'B // C', status: 'unknown'},
  ],
};
const submitted = [];
const view = W.tamPurchaseView(h, answer, missing, {
  filters: {country: 'alle', condition: 'NM', languages: []},
  onSave: (...args) => {
    submitted.push(args);
    return Promise.reject({detail: "Preis nicht lesbar: '-5' (etwa 12,50; leer oder 0 löscht den Eintrag)"});
  },
});
const visible = text(view);
const atId = (id) => all(view).find((node) => node.props.id === id);
const budget = atId('tam-zukauf-budget');
const live = all(view).find((node) => node.props.role === 'status');
budget.props.oninput({target: {value: '1.50'}});
const filtered = text(view);
budget.props.oninput({target: {value: 'invalid'}});
const invalid = text(atId('tam-zukauf-budget-invalid'));
const first = all(view).find((node) => node.props.dataset?.cardId === 'a');
const priceInput = all(first).find((node) => node.props.class === 'tam-cm-price');
const dateInput = all(first).find((node) => node.props.class === 'tam-cm-date');
priceInput.value = '-5';
dateInput.value = '2026-11-25';
all(first).find((node) => node.props.class === 'small tam-cm-save').props.onclick();
setImmediate(() => console.log(JSON.stringify({
  visible,
  filtered,
  invalid,
  labels: [budget.props['aria-label'], priceInput.props['aria-label'], dateInput.props['aria-label']],
  error: text(all(first).find((node) => node.props.class === 'note tam-cm-message')),
  staleRows: all(view).filter((node) => node.props.class === 'tam-cm-stale').map(text),
  stable: live === all(view).find((node) => node.props.role === 'status') && budget === atId('tam-zukauf-budget'),
  submitted,
})));
"""
    )
    assert isinstance(result, dict)
    visible = str(result["visible"])
    for phrase in (
        "TAM purchase list (3 card rows)",
        "All countries",
        "Near Mint (filter number unverified)",
        "Cardmarket price guide:",
        "8 of 10 printings matched",
        "1 omitted because the name did not match",
        "Price estimate, not an offer",
        "not a seller's offer",
        "not limited to Germany or Excellent condition",
        "lowest value from prices.eur and prices.eur_foil",
        "excludes oversized, digital, gold- or silver-bordered, memorabilia and token-layout cards",
        "(filename)",
        "(specified)",
        "Synthetische Karte",
        "TEST 1, Non-foil",
        "1 of 2 card rows without a price",
        "not in the saved deck",
        "Search Cardmarket ↗ (choose filters there)",
        "Save",
    ):
        assert phrase in visible
    assert "Showing 0 of 3 card rows" in str(result["filtered"])
    assert "0 of 0 card rows without a price" in str(result["filtered"])
    assert "1 row without a price" in str(result["filtered"])
    assert "Invalid budget" in str(result["invalid"])
    assert result["labels"] == [
        "Maximum budget per card in euros",
        "Cardmarket price in euros for Synthetische Karte (blank or 0: unknown)",
        "Date the price for Synthetische Karte was observed",
    ]
    assert result["error"] == (
        "Not saved: Enter a price such as 12.50. Leave it blank or enter 0 to remove it."
    )
    assert len(result["staleRows"]) == 2  # stale manual entry and unused stale guide
    assert all(str(row).startswith("Stale:") for row in result["staleRows"])
    assert result["stable"] is True
    assert result["submitted"] == [["a", "-5", "2026-11-25", "alle/NM/alle"]]
