"""
Testes da função analisar().

Como a análise não mede nada, dá para testar com dados inventados, sem
depender do estado real do computador. Para rodar:
    python -m unittest -v
"""

import unittest
from datetime import datetime

from diagnostico import analisar


def dados_inventados(ram=40, cpu=40, conectado=True, ping_ms=20, discos=None):
    """Monta uma coleta falsa, com tudo normal, mudando só o que o teste pedir."""
    if discos is None:
        discos = [{"nome": "C:\\", "livre_percent": 50}]
    return {
        "computador": "PC-TESTE",
        "data_hora": datetime(2026, 1, 1, 12, 0),
        "rede": {"conectado": conectado, "ping_ms": ping_ms},
        "ram_percent": ram,
        "cpu_percent": cpu,
        "discos": discos,
    }


def nivel(resultados, tipo, posicao=0):
    """Pega o nível de um item do resultado (posicao serve para vários discos)."""
    itens = [item for item in resultados["itens"] if item["tipo"] == tipo]
    return itens[posicao]["nivel"]


class TestRam(unittest.TestCase):
    def test_90_e_critico(self):
        self.assertEqual(nivel(analisar(dados_inventados(ram=90)), "ram"), "critico")

    def test_70_e_alto(self):
        self.assertEqual(nivel(analisar(dados_inventados(ram=70)), "ram"), "alto")

    def test_40_e_normal(self):
        self.assertEqual(nivel(analisar(dados_inventados(ram=40)), "ram"), "normal")

    # Fronteiras: a regra é "acima de", então o valor exato fica no nível de baixo.
    def test_exatamente_60_e_normal(self):
        self.assertEqual(nivel(analisar(dados_inventados(ram=60)), "ram"), "normal")

    def test_exatamente_80_e_alto(self):
        self.assertEqual(nivel(analisar(dados_inventados(ram=80)), "ram"), "alto")


class TestCpu(unittest.TestCase):
    def test_95_e_critico(self):
        self.assertEqual(nivel(analisar(dados_inventados(cpu=95)), "cpu"), "critico")

    def test_65_e_alto(self):
        self.assertEqual(nivel(analisar(dados_inventados(cpu=65)), "cpu"), "alto")

    def test_exatamente_60_e_normal(self):
        self.assertEqual(nivel(analisar(dados_inventados(cpu=60)), "cpu"), "normal")

    def test_exatamente_80_e_alto(self):
        self.assertEqual(nivel(analisar(dados_inventados(cpu=80)), "cpu"), "alto")


class TestRede(unittest.TestCase):
    def test_sem_internet_e_critico(self):
        dados = dados_inventados(conectado=False, ping_ms=None)
        self.assertEqual(nivel(analisar(dados), "rede"), "critico")

    def test_ping_alto_e_alto(self):
        self.assertEqual(nivel(analisar(dados_inventados(ping_ms=250)), "rede"), "alto")

    def test_ping_muito_alto_e_critico(self):
        self.assertEqual(nivel(analisar(dados_inventados(ping_ms=800)), "rede"), "critico")

    def test_ping_baixo_e_normal(self):
        self.assertEqual(nivel(analisar(dados_inventados(ping_ms=30)), "rede"), "normal")

    # Fronteiras: também "acima de", então 100 ms ainda é normal e 500 ms ainda é alto.
    def test_exatamente_100_ms_e_normal(self):
        self.assertEqual(nivel(analisar(dados_inventados(ping_ms=100)), "rede"), "normal")

    def test_exatamente_500_ms_e_alto(self):
        self.assertEqual(nivel(analisar(dados_inventados(ping_ms=500)), "rede"), "alto")


class TestDisco(unittest.TestCase):
    def disco(self, livre):
        return dados_inventados(discos=[{"nome": "C:\\", "livre_percent": livre}])

    def test_5_livre_e_critico(self):
        self.assertEqual(nivel(analisar(self.disco(5)), "disco"), "critico")

    def test_15_livre_e_alto(self):
        self.assertEqual(nivel(analisar(self.disco(15)), "disco"), "alto")

    def test_50_livre_e_normal(self):
        self.assertEqual(nivel(analisar(self.disco(50)), "disco"), "normal")

    # Fronteiras: a regra do disco é "abaixo de", então o valor exato fica no
    # nível de cima (menos grave): 10% livre é alto e 20% livre é normal.
    def test_exatamente_10_livre_e_alto(self):
        self.assertEqual(nivel(analisar(self.disco(10)), "disco"), "alto")

    def test_exatamente_20_livre_e_normal(self):
        self.assertEqual(nivel(analisar(self.disco(20)), "disco"), "normal")

    def test_cada_disco_e_analisado_separado(self):
        dados = dados_inventados(discos=[
            {"nome": "C:\\", "livre_percent": 5},
            {"nome": "D:\\", "livre_percent": 60},
        ])
        resultados = analisar(dados)
        self.assertEqual(nivel(resultados, "disco", 0), "critico")
        self.assertEqual(nivel(resultados, "disco", 1), "normal")

    def test_computador_sem_discos_nao_quebra(self):
        resultados = analisar(dados_inventados(discos=[]))
        self.assertEqual(len(resultados["itens"]), 3)  # RAM, CPU e rede


class TestTextos(unittest.TestCase):
    def test_normal_nao_tem_texto_de_problema(self):
        resultados = analisar(dados_inventados())
        for item in resultados["itens"]:
            self.assertIsNone(item["id_texto"])

    def test_ram_critica_usa_o_texto_certo(self):
        resultados = analisar(dados_inventados(ram=90))
        ram = [item for item in resultados["itens"] if item["tipo"] == "ram"][0]
        self.assertEqual(ram["id_texto"], "RAM-02")


if __name__ == "__main__":
    unittest.main()
