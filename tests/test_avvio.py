from agente_casa.cli import main


def test_cli_senza_comando():
    assert main([]) == 0
