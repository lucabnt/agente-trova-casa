def pytest_addoption(parser):
    parser.addoption(
        "--aggiorna-golden",
        action="store_true",
        help="scrive i file *.expected.json degli esempi (da rivedere prima del commit)",
    )
