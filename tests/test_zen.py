"""Synthetic, independent of customer documents."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from niba_test.contract_prices import ContractTableError, read_contract_table, reconcile_contract_invoice
from niba_test.invoice import InvoiceError, calculate, estimate_invoice, parse_text

CONTRACT = """Producto: niba Zen OCU
TUS PRECIOS
Potencia (€/kW día) Energía (€/kWh)
Periodo Importe Periodo Importe
Potencia Punta (P1) L-V 08:00 a 24:00 0,080 Energía 0,150
Potencia Valle (P2) L-V 00:00 a 8:00 S-D-F 00:00 a 24:00
0,060
i A estos precios se añaden: cuota del bono social (0.020 €/día)"""

INVOICE = """
Importe potencia Punta 4,00 kW - 30 días 0,080 €/kW día 9,60€
Importe potencia Valle 4,00 kW - 30 días 0,060 €/kW día 7,20€
Energía Activa 100 kWh 0,150 €/kWh 15,00€
Alquiler Aparato Medida 30 días 0,030 €/día 0,90€
Financiación Bono Social 30 días 0,020 €/día 0,60€
Impuesto Eléctrico 32,40 € 5 % 1,62€
IVA 34,92 € 21 % 7,33€
"""
BILL = dict(start_at="2026-09-01", end_at="2026-09-30", act_total_consumption=100,
            nm_term_ener=15, term_power=16.8, nm_rental_amount=.9, nm_amount_ie=1.62,
            tax_amount=7.33, base_amount=34.92, total_amount=42.25)


def test_flat_rounding_and_projection():
    rates = reconcile_contract_invoice(read_contract_table(CONTRACT), parse_text(INVOICE, BILL))
    amounts = dict.fromkeys(("punta", "llano", "valle"), Decimal("0.04"))
    assert calculate(amounts, 0, 1, rates)["energia_eur"] == 0.02
    start = date(2026, 11, 1)
    rows = [{"date": (start + timedelta(days=n)).isoformat(), "total_active_value": 2.4,
             "hour_measurements": [{"hour": f"{h:02}:00", "active_value": .1} for h in range(24)]}
            for n in range(21)]
    contract = {"product": {"code": "FL_PRECIO_FIJO_OCU", "atr_tariff": "018",
                            "powers": [{"key": k, "value": 4} for k in ("P1", "P2")]}}
    result = estimate_invoice(rows, start, date(2026, 11, 30), date(2026, 11, 22), rates, contract)
    assert result["acumulado"]["energia_eur"] == 7.56
    assert result["prevision"]["energia_eur"] == 10.8


@pytest.mark.parametrize("bad", ["0,150 0,160", "-0,150", ""])
def test_ambiguous_fixed_rate(bad):
    with pytest.raises(ContractTableError):
        read_contract_table(CONTRACT.replace("0,150", bad))


def test_documents_must_agree():
    with pytest.raises(ContractTableError):
        reconcile_contract_invoice(read_contract_table(CONTRACT.replace("0,150", "0,151")),
                                   parse_text(INVOICE, BILL))
    with pytest.raises(InvoiceError):
        parse_text(INVOICE + "Energía Activa Valle 1 kWh 0,150 €/kWh 0,15€", BILL)
    with pytest.raises(InvoiceError):
        parse_text(INVOICE, dict(BILL, total_amount=43))
