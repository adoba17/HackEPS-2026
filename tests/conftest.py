"""Configuració comuna dels tests.

- CUINA_LOGIN_DEMO=1: els tests que no proven comptes entren amb nom + rol (mode demo).
  Els tests de comptes (test_cuentas.py) ho desactiven.
- Mai es fa servir cap clau real d'IA ni de veu durant els tests.
"""

import pytest


@pytest.fixture(autouse=True)
def _entorn_de_tests(monkeypatch):
    monkeypatch.setenv("CUINA_LOGIN_DEMO", "1")
    monkeypatch.setenv("CUINA_PBKDF2_ITER", "1000")  # contrasenyes ràpides als tests
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
