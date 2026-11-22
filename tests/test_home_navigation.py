from pathlib import Path

import banco
from streamlit.testing.v1 import AppTest


def test_card_da_central_abre_area_correspondente(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB_PATH", tmp_path / "coadi.db")
    app_path = Path(__file__).resolve().parents[1] / "app.py"

    app = AppTest.from_file(str(app_path), default_timeout=20).run()

    assert not app.exception
    assert app.sidebar.radio(key="menu_principal").value == "0. Central de comando"
    assert len(app.get("markdown")) > 0
    cards = [
        item.value
        for item in app.get("markdown")
        if 'class="flip-card"' in item.value
    ]
    assert "SEI-RN oficial" in cards[0]
    assert "ÁREA 01" in cards[0]
    sei_link = next(
        item for item in app.get("link_button") if item.key == "home_open_sei"
    )
    assert sei_link.url == "https://sei.rn.gov.br/sei/"

    app.button(key="home_open_medicoes").click().run()

    assert not app.exception
    assert app.session_state["menu_principal"] == "3. Medições e pagamentos"
    assert any("Medições e pagamentos" in item.value for item in app.title)
