"""
Scanner de Diagnóstico de PC

Faz um check-up do computador em três etapas separadas:
    1. coletar()         mede o estado da máquina (não decide nada)
    2. analisar()        classifica cada medida em normal, alto ou crítico
    3. gerar_relatorio() monta um relatório em HTML e abre no navegador

Uso:
    python diagnostico.py
"""

import html
import platform
import re
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

import psutil


# ---------------------------------------------------------------------------
# Tabelas de configuração
# Tudo que alguém pode querer ajustar fica aqui, separado da lógica.
# ---------------------------------------------------------------------------

# 8.8.8.8 é o DNS público do Google: fica sempre no ar, então se ele não
# responde, o problema quase certamente está na nossa conexão.
ENDERECO_PING = "8.8.8.8"
TEMPO_LIMITE_PING_S = 3

# A CPU varia muito de um instante para outro. Medir a média de alguns
# segundos evita que um pico momentâneo pareça um problema.
SEGUNDOS_MEDICAO_CPU = 3

# Sistemas de arquivos que não fazem sentido medir. O squashfs é usado pelos
# pacotes "snap" do Linux: são imagens somente leitura que aparecem sempre
# 100% cheias, o que geraria um alarme falso de disco cheio.
SISTEMAS_IGNORADOS = {"squashfs"}

# Limites de cada nível. Para RAM, CPU e rede, passar do valor piora o nível.
# Para o disco a regra é invertida: o que importa é o espaço livre, então
# ficar ABAIXO do valor é que piora.
LIMITES = {
    "ram":   {"alto": 60,  "critico": 80},   # % de uso
    "cpu":   {"alto": 60,  "critico": 80},   # % de uso
    "rede":  {"alto": 100, "critico": 500},  # ms de ping
    "disco": {"alto": 20,  "critico": 10},   # % livre
}

# Textos que aparecem no relatório. Os ids (RAM-01 etc.) só organizam a
# tabela por dentro do código; eles nunca aparecem para o usuário.
TEXTOS = {
    "RAM-01": {
        "problema": "A memória está bastante ocupada, e o computador pode começar a ficar lento.",
        "sugestao": "Feche programas que não está usando.",
    },
    "RAM-02": {
        "problema": "A memória está quase toda ocupada, e o computador pode travar ou ficar muito lento.",
        "sugestao": "Veja no Gerenciador de Tarefas o que está consumindo mais memória. "
                    "Se acontecer sempre, considere aumentar a RAM.",
    },
    "CPU-01": {
        "problema": "O processador está trabalhando bastante, e o computador pode responder mais devagar.",
        "sugestao": "Veja no Gerenciador de Tarefas qual programa está usando mais o processador.",
    },
    "CPU-02": {
        "problema": "O processador está sobrecarregado, e o computador pode travar.",
        "sugestao": "Encerre programas travados. Se continuar, verifique superaquecimento "
                    "e faça uma verificação de vírus.",
    },
    "NET-01": {
        "problema": "A conexão está lenta, e sites e chamadas de vídeo podem demorar ou travar.",
        "sugestao": "Aproxime-se do roteador ou use cabo. Se não resolver, reinicie o roteador.",
    },
    "NET-02": {
        "problema": "O computador está sem internet ou com uma conexão muito lenta.",
        "sugestao": "Verifique o cabo ou o Wi-Fi e reinicie o roteador.",
    },
    "DSK-01": {
        "problema": "O disco está ficando cheio, e o computador pode ficar mais lento.",
        "sugestao": "Limpe arquivos temporários e esvazie a lixeira.",
    },
    "DSK-02": {
        "problema": "O disco está quase cheio, e atualizações podem falhar e o computador pode travar.",
        "sugestao": "Remova programas que não usa e mova arquivos grandes para outro disco ou para a nuvem.",
    },
}

# Qual texto usar para cada combinação de item e nível.
# Nível normal não tem texto, porque não há problema para explicar.
ID_DO_TEXTO = {
    ("ram", "alto"): "RAM-01",   ("ram", "critico"): "RAM-02",
    ("cpu", "alto"): "CPU-01",   ("cpu", "critico"): "CPU-02",
    ("rede", "alto"): "NET-01",  ("rede", "critico"): "NET-02",
    ("disco", "alto"): "DSK-01", ("disco", "critico"): "DSK-02",
}

# Pasta onde os relatórios são salvos, ao lado do programa. Quando ele vira
# um .exe (PyInstaller), o __file__ aponta para uma pasta temporária que é
# apagada ao fechar; por isso, nesse caso, usamos a pasta do próprio .exe.
if getattr(sys, "frozen", False):
    PASTA_BASE = Path(sys.executable).resolve().parent
else:
    PASTA_BASE = Path(__file__).resolve().parent
PASTA_RELATORIOS = PASTA_BASE / "relatorios"


# ---------------------------------------------------------------------------
# Etapa 1: Coleta (só mede, não decide nada)
# ---------------------------------------------------------------------------

def medir_rede():
    """Faz um ping e devolve se está conectado e o tempo de resposta em ms."""
    # O comando ping muda de um sistema para outro:
    # no Windows "-n 1" manda um pacote; no Linux/macOS é "-c 1".
    if platform.system() == "Windows":
        comando = ["ping", "-n", "1", "-w", str(TEMPO_LIMITE_PING_S * 1000), ENDERECO_PING]
    else:
        comando = ["ping", "-c", "1", "-W", str(TEMPO_LIMITE_PING_S), ENDERECO_PING]

    sem_internet = {"conectado": False, "ping_ms": None}

    try:
        saida = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            errors="replace",  # o terminal do Windows usa outra codificação de acentos
            timeout=TEMPO_LIMITE_PING_S + 2,  # garante que o programa nunca fica preso
        )
    except (subprocess.TimeoutExpired, OSError):
        # Qualquer falha ao rodar o ping é tratada como "sem internet":
        # a coleta só anota e segue em frente, nunca trava.
        return sem_internet

    # Procura o tempo na saída do ping. Cobre o Linux ("time=16.7 ms") e o
    # Windows em inglês ("time=16ms", "time<1ms") ou português ("tempo=16ms").
    achado = re.search(r"(?:time|tempo)[=<]\s*([\d.,]+)\s*ms", saida.stdout)

    # Só conta como conectado se veio um tempo de resposta. Olhar apenas o
    # código de saída não basta: no Windows, a mensagem "Host de destino
    # inacessível" vem do próprio roteador e o ping diz que deu certo.
    if not achado:
        return sem_internet

    ping_ms = float(achado.group(1).replace(",", "."))
    return {"conectado": True, "ping_ms": round(ping_ms, 1)}


def medir_ram():
    """Devolve a porcentagem de memória RAM em uso."""
    return psutil.virtual_memory().percent


def medir_cpu():
    """Devolve o uso médio do processador durante alguns segundos."""
    return psutil.cpu_percent(interval=SEGUNDOS_MEDICAO_CPU)


def medir_discos():
    """Devolve uma lista com o espaço livre (%) de cada partição legível."""
    discos = []

    for particao in psutil.disk_partitions():
        # Drive de CD/DVD vazio no Windows aparece sem sistema de arquivos.
        if not particao.fstype or "cdrom" in particao.opts:
            continue
        if particao.fstype in SISTEMAS_IGNORADOS:
            continue

        try:
            uso = psutil.disk_usage(particao.mountpoint)
        except OSError:
            # Partições do sistema sem permissão de leitura: pula sem travar.
            continue

        discos.append({
            "nome": particao.mountpoint,  # "C:\" no Windows, "/" no Linux
            "livre_percent": round(100 - uso.percent, 1),
        })

    return discos


def coletar():
    """Mede tudo, na mesma ordem do fluxograma, e devolve um dicionário."""
    return {
        "computador": platform.node(),
        "data_hora": datetime.now(),
        "rede": medir_rede(),
        "ram_percent": medir_ram(),
        "cpu_percent": medir_cpu(),
        "discos": medir_discos(),
    }


# ---------------------------------------------------------------------------
# Etapa 2: Análise (só classifica, não mede nada)
# Em todas as regras o caso mais grave é testado primeiro.
# ---------------------------------------------------------------------------

def classificar_uso(percent, limites):
    """RAM e CPU: quanto mais uso, pior."""
    if percent > limites["critico"]:
        return "critico"
    if percent > limites["alto"]:
        return "alto"
    return "normal"


def classificar_rede(rede, limites):
    """Rede: sem internet já é crítico, sem nem olhar o tempo do ping."""
    if not rede["conectado"]:
        return "critico"
    if rede["ping_ms"] > limites["critico"]:
        return "critico"
    if rede["ping_ms"] > limites["alto"]:
        return "alto"
    return "normal"


def classificar_disco(livre_percent, limites):
    """Disco: regra invertida, quanto MENOS espaço livre, pior."""
    if livre_percent < limites["critico"]:
        return "critico"
    if livre_percent < limites["alto"]:
        return "alto"
    return "normal"


def montar_item(tipo, nome, valor, nivel):
    """Junta o resultado de um item com o id do texto de problema, se houver."""
    return {
        "tipo": tipo,
        "nome": nome,
        "valor": valor,
        "nivel": nivel,
        "id_texto": ID_DO_TEXTO.get((tipo, nivel)),  # None quando é normal
    }


def analisar(dados):
    """Classifica cada medida da coleta e devolve a lista de resultados."""
    itens = [
        montar_item("ram", "RAM", dados["ram_percent"],
                    classificar_uso(dados["ram_percent"], LIMITES["ram"])),
        montar_item("cpu", "CPU", dados["cpu_percent"],
                    classificar_uso(dados["cpu_percent"], LIMITES["cpu"])),
        montar_item("rede", "Rede", dados["rede"],
                    classificar_rede(dados["rede"], LIMITES["rede"])),
    ]

    # Cada disco é analisado separadamente.
    for disco in dados["discos"]:
        itens.append(montar_item(
            "disco", "Disco", disco,
            classificar_disco(disco["livre_percent"], LIMITES["disco"]),
        ))

    return {
        "computador": dados["computador"],
        "data_hora": dados["data_hora"],
        "itens": itens,
    }


# ---------------------------------------------------------------------------
# Etapa 3: Relatório
# ---------------------------------------------------------------------------

NOME_DO_NIVEL = {"normal": "Normal", "alto": "Alto", "critico": "Crítico"}

CSS = """
* { box-sizing: border-box; }
body {
    margin: 0;
    background: #f4f5f7;
    color: #1f2328;
    font-family: "Segoe UI", system-ui, -apple-system, Roboto, Arial, sans-serif;
    font-size: 16px;
    line-height: 1.5;
}
main { max-width: 760px; margin: 32px auto; padding: 0 16px; }
header { margin-bottom: 20px; }
h1 { font-size: 24px; margin: 0 0 4px; }
.info { color: #57606a; margin: 0; }
.resumo {
    background: #fff;
    border: 1px solid #d0d7de;
    border-left-width: 6px;
    border-radius: 4px;
    padding: 14px 18px;
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 20px;
}
.lista { background: #fff; border: 1px solid #d0d7de; border-radius: 4px; }
.item { padding: 14px 18px; border-top: 1px solid #d0d7de; }
.item:first-child { border-top: none; }
.linha { display: flex; align-items: center; gap: 12px; }
.nome { font-weight: 600; min-width: 70px; }
.valor { flex: 1; font-variant-numeric: tabular-nums; }
.nivel {
    font-size: 14px;
    font-weight: 600;
    padding: 2px 10px;
    border-radius: 3px;
    border: 1px solid;
    min-width: 76px;
    text-align: center;
}
.detalhe { margin: 8px 0 0; padding-left: 82px; }
.detalhe p { margin: 2px 0; }
.normal  { color: #1a5e2c; background: #e7f4ea; border-color: #9fd3ae; }
.alto    { color: #6b4b00; background: #fff4d1; border-color: #e5c56b; }
.critico { color: #9b1c1c; background: #fdeaea; border-color: #eba5a5; }
.resumo.normal, .resumo.alto, .resumo.critico { background: #fff; }
footer { color: #57606a; font-size: 14px; margin-top: 16px; }
@media (max-width: 520px) { .detalhe { padding-left: 0; } }
"""


def formatar_valor(item):
    """Transforma o valor medido em texto curto, como "87%" ou "45 ms"."""
    if item["tipo"] == "rede":
        rede = item["valor"]
        return f"{rede['ping_ms']:.0f} ms" if rede["conectado"] else "sem internet"
    if item["tipo"] == "disco":
        # No Windows o nome vem como "C:\"; tirar a barra deixa só "C:".
        nome = item["valor"]["nome"].rstrip("\\") or item["valor"]["nome"]
        return f"{nome} {item['valor']['livre_percent']:.0f}% livre"
    return f"{item['valor']:.0f}%"


def texto_resumo(quantidade):
    if quantidade == 0:
        return "Nenhum problema encontrado"
    if quantidade == 1:
        return "1 problema encontrado"
    return f"{quantidade} problemas encontrados"


def nivel_mais_grave(itens):
    niveis = {item["nivel"] for item in itens}
    for nivel in ("critico", "alto"):
        if nivel in niveis:
            return nivel
    return "normal"


def montar_html(resultados):
    """Monta o HTML completo do relatório, com o CSS embutido."""
    itens = resultados["itens"]
    problemas = [item for item in itens if item["nivel"] != "normal"]
    # html.escape evita que um nome estranho de computador ou disco quebre a página.
    computador = html.escape(resultados["computador"])
    data_hora = f"{resultados['data_hora']:%d/%m/%Y às %H:%M}"

    linhas = []
    for item in itens:
        nivel = item["nivel"]
        bloco = (
            f'<div class="item">'
            f'<div class="linha">'
            f'<span class="nome">{item["nome"]}</span>'
            f'<span class="valor">{html.escape(formatar_valor(item))}</span>'
            f'<span class="nivel {nivel}">{NOME_DO_NIVEL[nivel]}</span>'
            f'</div>'
        )
        if item["id_texto"]:
            texto = TEXTOS[item["id_texto"]]
            bloco += (
                f'<div class="detalhe">'
                f'<p><strong>Problema:</strong> {texto["problema"]}</p>'
                f'<p><strong>O que fazer:</strong> {texto["sugestao"]}</p>'
                f'</div>'
            )
        linhas.append(bloco + "</div>")

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Diagnóstico de {computador}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<header>
<h1>Diagnóstico do computador</h1>
<p class="info">Computador: <strong>{computador}</strong></p>
<p class="info">Data e hora: {data_hora}</p>
</header>
<div class="resumo {nivel_mais_grave(itens)}">{texto_resumo(len(problemas))}</div>
<div class="lista">
{"".join(linhas)}
</div>
<footer>Gerado pelo Scanner de Diagnóstico de PC.</footer>
</main>
</body>
</html>
"""


def gerar_relatorio(resultados, abrir=True):
    """Salva o relatório em HTML e abre no navegador. Devolve o caminho do arquivo."""
    PASTA_RELATORIOS.mkdir(exist_ok=True)
    # Data e hora no nome do arquivo: assim um relatório novo não apaga o
    # anterior, e dá para comparar o "antes" e o "depois" de um atendimento.
    nome = f"diagnostico_{resultados['data_hora']:%Y-%m-%d_%H-%M-%S}.html"
    caminho = PASTA_RELATORIOS / nome
    caminho.write_text(montar_html(resultados), encoding="utf-8")

    if abrir:
        webbrowser.open(caminho.as_uri())
    return caminho


# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"Coletando dados (leva uns {SEGUNDOS_MEDICAO_CPU + 2} segundos)...")
    dados = coletar()
    resultados = analisar(dados)
    caminho = gerar_relatorio(resultados)

    problemas = sum(1 for item in resultados["itens"] if item["nivel"] != "normal")
    print(texto_resumo(problemas) + ".")
    print(f"Relatório salvo em: {caminho}")
