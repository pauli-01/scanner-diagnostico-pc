"""
Testes da função analisar() e da montagem do relatório.

Como a análise não mede nada, dá para testar com dados inventados, sem
depender do estado real do computador. Para rodar:
    python -m unittest -v
"""

import unittest
from datetime import datetime

from diagnostico import ALTO, CRITICO, NORMAL, analisar, montar_html, texto_resumo


def dados_inventados(ram=40, cpu=40, conectado=True, ping_ms=20, discos=None):
    """Monta uma coleta falsa com tudo normal, mudando só o que o teste pedir."""
    if discos is None:
        discos = [{"nome": "C:\\", "livre_percent": 50}]
    if not conectado:
        ping_ms = None
    return {
        "computador": "PC-TESTE",
        "data_hora": datetime(2026, 1, 1, 10, 0),
        "rede": {"conectado": conectado, "ping_ms": ping_ms},
        "ram_percent": ram,
        "cpu_percent": cpu,
        "discos": discos,
    }


def nivel_de(resultados, tipo):
    """Devolve o nível do primeiro item de um tipo (ram, cpu, rede ou disco)."""
    for item in resultados["itens"]:
        if item["tipo"] == tipo:
            return item["nivel"]
    raise AssertionError(f"item {tipo} não encontrado")


def nivel_disco(livre_percent):
    dados = dados_inventados(discos=[{"nome": "C:\\", "livre_percent": livre_percent}])
    return nivel_de(analisar(dados), "disco")


class TestRAM(unittest.TestCase):
    def test_90_e_critico(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(ram=90)), "ram"), CRITICO)

    def test_70_e_alto(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(ram=70)), "ram"), ALTO)

    def test_40_e_normal(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(ram=40)), "ram"), NORMAL)

    def test_fronteira_60_e_normal(self):
        # A regra é "acima de 60%" para alto. Exatamente 60 ainda não passou.
        self.assertEqual(nivel_de(analisar(dados_inventados(ram=60)), "ram"), NORMAL)

    def test_fronteira_80_e_alto(self):
        # A regra é "acima de 80%" para crítico. Exatamente 80 fica em alto.
        self.assertEqual(nivel_de(analisar(dados_inventados(ram=80)), "ram"), ALTO)


class TestCPU(unittest.TestCase):
    def test_95_e_critico(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(cpu=95)), "cpu"), CRITICO)

    def test_65_e_alto(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(cpu=65)), "cpu"), ALTO)

    def test_fronteira_60_e_normal(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(cpu=60)), "cpu"), NORMAL)

    def test_fronteira_80_e_alto(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(cpu=80)), "cpu"), ALTO)


class TestRede(unittest.TestCase):
    def test_sem_internet_e_critico(self):
        resultados = analisar(dados_inventados(conectado=False))
        self.assertEqual(nivel_de(resultados, "rede"), CRITICO)

    def test_ping_baixo_e_normal(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(ping_ms=30)), "rede"), NORMAL)

    def test_ping_300_e_alto(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(ping_ms=300)), "rede"), ALTO)

    def test_ping_800_e_critico(self):
        self.assertEqual(nivel_de(analisar(dados_inventados(ping_ms=800)), "rede"), CRITICO)

    def test_fronteira_100_ms_e_normal(self):
        # "Ping até 100 ms" é normal, então 100 ms em ponto ainda é normal.
        self.assertEqual(nivel_de(analisar(dados_inventados(ping_ms=100)), "rede"), NORMAL)

    def test_fronteira_500_ms_e_alto(self):
        # Crítico é "acima de 500 ms", então 500 ms em ponto fica em alto.
        self.assertEqual(nivel_de(analisar(dados_inventados(ping_ms=500)), "rede"), ALTO)


class TestDisco(unittest.TestCase):
    def test_5_livre_e_critico(self):
        self.assertEqual(nivel_disco(5), CRITICO)

    def test_15_livre_e_alto(self):
        self.assertEqual(nivel_disco(15), ALTO)

    def test_50_livre_e_normal(self):
        self.assertEqual(nivel_disco(50), NORMAL)

    def test_fronteira_10_livre_e_alto(self):
        # Crítico é "menos de 10% livre". Com 10% em ponto ainda não é menos.
        self.assertEqual(nivel_disco(10), ALTO)

    def test_fronteira_20_livre_e_normal(self):
        # Normal é "20% livre ou mais", então 20% em ponto é normal.
        self.assertEqual(nivel_disco(20), NORMAL)

    def test_cada_disco_e_analisado_separadamente(self):
        discos = [
            {"nome": "C:\\", "livre_percent": 5},
            {"nome": "D:\\", "livre_percent": 15},
            {"nome": "E:\\", "livre_percent": 60},
        ]
        resultados = analisar(dados_inventados(discos=discos))
        niveis = [i["nivel"] for i in resultados["itens"] if i["tipo"] == "disco"]
        self.assertEqual(niveis, [CRITICO, ALTO, NORMAL])

    def test_sem_discos_nao_quebra(self):
        resultados = analisar(dados_inventados(discos=[]))
        self.assertEqual(len(resultados["itens"]), 3)  # só rede, RAM e CPU


class TestCodigosInternos(unittest.TestCase):
    def test_item_normal_nao_tem_codigo(self):
        resultados = analisar(dados_inventados())
        for item in resultados["itens"]:
            self.assertIsNone(item["codigo"])

    def test_ram_critica_recebe_ram_02(self):
        resultados = analisar(dados_inventados(ram=90))
        ram = next(i for i in resultados["itens"] if i["tipo"] == "ram")
        self.assertEqual(ram["codigo"], "RAM-02")

    def test_sem_internet_recebe_net_02(self):
        resultados = analisar(dados_inventados(conectado=False))
        rede = next(i for i in resultados["itens"] if i["tipo"] == "rede")
        self.assertEqual(rede["codigo"], "NET-02")


class TestRelatorio(unittest.TestCase):
    """Confere o HTML montado, sem salvar arquivo nem abrir o navegador."""

    def test_nao_mostra_codigos_internos(self):
        dados = dados_inventados(ram=90, cpu=90, conectado=False,
                                 discos=[{"nome": "C:\\", "livre_percent": 5}])
        pagina = montar_html(analisar(dados))
        for codigo in ["RAM-02", "CPU-02", "NET-02", "DSK-02"]:
            self.assertNotIn(codigo, pagina)

    def test_mostra_problema_e_sugestao(self):
        pagina = montar_html(analisar(dados_inventados(ram=90)))
        self.assertIn("A memória está quase toda ocupada", pagina)
        self.assertIn("O que fazer:", pagina)

    def test_resumo(self):
        self.assertEqual(texto_resumo(analisar(dados_inventados())["itens"]),
                         "Nenhum problema encontrado")
        self.assertEqual(texto_resumo(analisar(dados_inventados(ram=70))["itens"]),
                         "1 problema encontrado")
        self.assertEqual(texto_resumo(analisar(dados_inventados(ram=70, cpu=90))["itens"]),
                         "2 problemas encontrados")

    def test_item_normal_nao_tem_problema(self):
        pagina = montar_html(analisar(dados_inventados()))
        self.assertNotIn("Problema:", pagina)


if __name__ == "__main__":
    unittest.main()
