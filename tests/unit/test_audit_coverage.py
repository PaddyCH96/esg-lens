from scripts.audit_coverage import audit


def test_frozen_ledger_sensitivity(capsys):
    audit()
    output = capsys.readouterr().out
    assert "Replayed 150 companies" in output
    assert "45 day decay 115 115" in output
    assert "equal sources 147 149" in output
    assert "half penalty 147 147" in output
