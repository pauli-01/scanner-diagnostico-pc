"""
Scanner de Diagnóstico de PC

Faz um check-up do computador, como o scanner de uma oficina faz com um carro.
O programa é dividido em três etapas independentes:

    dados = coletar()              # só mede, não decide nada
    resultados = analisar(dados)   # só classifica: normal, alto ou crítico
    gerar_relatorio(resultados)    # monta o HTML e abre no navegador

Para rodar:
    python diagnostico.py
"""

import html
import platform
import re
import socket
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path

import psutil


# ---------------------------------------------------------------------------
# Configurações da coleta
# ---------------------------------------------------------------------------

# Servidor DNS público do Google: fica sempre no ar, então serve como teste
# de "tenho internet?".
ENDERECO_PING = "8.8.8.8"

# Quanto tempo esperar a resposta do ping antes de desistir.
TIMEOUT_PING_SEGUNDOS = 3

# A CPU varia muito de um instante para o outro. Medir a média de alguns
# segundos evita que um pico momentâneo pareça um problema.
INTERVALO_CPU_SEGUNDOS = 3

# Tipos de partição que não fazem sentido medir:
# - squashfs: no Linux, cada pacote "snap" vira uma partição sempre 100% cheia
#   (é só leitura de propósito), o que geraria um alerta falso de disco cheio.
# - iso9660 / udf: CD e DVD, que também estão sempre "cheios".
TIPOS_PARTICAO_IGNORADOS = {"squashfs", "iso9660", "udf"}

# Partições pequenas que o Linux usa só para ligar o computador (boot).
# O usuário não guarda arquivos nelas, então não faz sentido aparecerem
# no relatório como se fossem um disco.
PARTICOES_SISTEMA_IGNORADAS = {"/boot", "/boot/efi", "/efi"}


# ---------------------------------------------------------------------------
# Configurações da análise
# ---------------------------------------------------------------------------

# Os três níveis possíveis para qualquer item.
NORMAL = "normal"
ALTO = "alto"
CRITICO = "critico"

# Limites de cada item. Para mudar uma regra, basta mudar o número aqui.
# RAM, CPU e rede: quanto MAIOR o valor, pior (passou do limite, sobe o nível).
# Disco: quanto MENOR o espaço livre, pior (ficou abaixo do limite, sobe o nível).
LIMITES = {
    "ram": {"alto": 60, "critico": 80},     # % de uso
    "cpu": {"alto": 60, "critico": 80},     # % de uso
    "rede": {"alto": 100, "critico": 500},  # ms de ping
    "disco": {"alto": 20, "critico": 10},   # % livre
}

# Identificador interno de cada problema. Serve para ligar o resultado da
# análise ao texto de problema e sugestão do relatório. Não aparece na tela.
CODIGOS = {
    ("ram", ALTO): "RAM-01",
    ("ram", CRITICO): "RAM-02",
    ("cpu", ALTO): "CPU-01",
    ("cpu", CRITICO): "CPU-02",
    ("rede", ALTO): "NET-01",
    ("rede", CRITICO): "NET-02",
    ("disco", ALTO): "DSK-01",
    ("disco", CRITICO): "DSK-02",
}


# ---------------------------------------------------------------------------
# Configurações do relatório
# ---------------------------------------------------------------------------

# Texto de cada problema em linguagem simples e o que a pessoa pode fazer.
# O código (RAM-01 etc.) só organiza a tabela e nunca aparece no relatório.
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

# Como cada nível aparece escrito na tela. O nível vai sempre por extenso,
# além da cor, para quem não distingue cores (ou imprime em preto e branco).
NOMES_NIVEL = {NORMAL: "Normal", ALTO: "Alto", CRITICO: "Crítico"}

# Pasta onde os relatórios são salvos, ao lado deste arquivo.
PASTA_RELATORIOS = Path(__file__).parent / "relatorios"


# ---------------------------------------------------------------------------
# Etapa 1: Coleta
# ---------------------------------------------------------------------------

def medir_rede():
    """Faz um ping e devolve se há conexão e o tempo de resposta em ms."""
    # O comando ping muda de sistema para sistema:
    # no Windows "-n 1" manda um pacote e "-w" é o tempo limite em milissegundos;
    # no Linux/macOS "-c 1" manda um pacote e "-W" é o tempo limite em segundos.
    if platform.system() == "Windows":
        comando = ["ping", "-n", "1", "-w", str(TIMEOUT_PING_SEGUNDOS * 1000), ENDERECO_PING]
    else:
        comando = ["ping", "-c", "1", "-W", str(TIMEOUT_PING_SEGUNDOS), ENDERECO_PING]

    sem_internet = {"conectado": False, "ping_ms": None}

    try:
        processo = subprocess.run(
            comando,
            capture_output=True,
            text=True,
            errors="ignore",  # o Windows em português usa acentos em outra codificação
            timeout=TIMEOUT_PING_SEGUNDOS + 2,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        # Sem resposta, ou o comando ping nem existe na máquina:
        # anotamos "sem internet" e seguimos, sem travar o programa.
        return sem_internet

    # Procuramos o tempo na saída do ping, por exemplo:
    #   Linux:   "time=23.4 ms"
    #   Windows: "tempo=23ms" ou "tempo<1ms"
    # Olhar o texto é mais confiável que o código de saída, porque o Windows
    # às vezes devolve "sucesso" mesmo quando a resposta é "host inacessível".
    encontrado = re.search(r"[=<]\s*([\d.,]+)\s*ms", processo.stdout)
    if not encontrado:
        return sem_internet

    tempo_ms = float(encontrado.group(1).replace(",", "."))
    return {"conectado": True, "ping_ms": round(tempo_ms, 1)}


def medir_ram():
    """Devolve a porcentagem de memória RAM em uso."""
    return psutil.virtual_memory().percent


def medir_cpu():
    """Devolve o uso médio do processador durante alguns segundos."""
    return psutil.cpu_percent(interval=INTERVALO_CPU_SEGUNDOS)


def medir_discos():
    """Devolve uma lista com o espaço livre (em %) de cada disco/partição."""
    discos = []
    dispositivos_vistos = set()

    for particao in psutil.disk_partitions(all=False):
        # No Windows, um drive de CD aparece com "cdrom" nas opções.
        if "cdrom" in particao.opts or particao.fstype in TIPOS_PARTICAO_IGNORADOS:
            continue

        if particao.mountpoint in PARTICOES_SISTEMA_IGNORADAS:
            continue

        # Alguns sistemas montam o mesmo disco em mais de uma pasta.
        # Medimos cada disco físico só uma vez para não repetir no relatório.
        if particao.device in dispositivos_vistos:
            continue

        try:
            uso = psutil.disk_usage(particao.mountpoint)
        except (PermissionError, OSError):
            # Drive de CD vazio ou partição do sistema sem permissão:
            # pulamos esta e continuamos com as outras.
            continue

        dispositivos_vistos.add(particao.device)
        livre_percent = round(100 - uso.percent, 1)
        discos.append({"nome": particao.mountpoint, "livre_percent": livre_percent})

    return discos


def coletar():
    """Mede o estado do computador. Não classifica nada, só anota os valores.

    A ordem segue o fluxograma: rede, RAM, CPU e discos.
    """
    return {
        "computador": socket.gethostname(),
        "data_hora": datetime.now(),
        "rede": medir_rede(),
        "ram_percent": medir_ram(),
        "cpu_percent": medir_cpu(),
        "discos": medir_discos(),
    }


# ---------------------------------------------------------------------------
# Etapa 2: Análise
# ---------------------------------------------------------------------------

def classificar_uso(valor, limites):
    """Classifica um valor em que MAIOR é pior (RAM, CPU, ping).

    Testa primeiro o caso mais grave. Se testasse "acima de 60" antes de
    "acima de 80", um valor de 90 pararia no primeiro teste e sairia "alto".
    """
    if valor > limites["critico"]:
        return CRITICO
    if valor > limites["alto"]:
        return ALTO
    return NORMAL


def classificar_livre(livre_percent, limites):
    """Classifica o disco, em que MENOR espaço livre é pior (regra invertida)."""
    if livre_percent < limites["critico"]:
        return CRITICO
    if livre_percent < limites["alto"]:
        return ALTO
    return NORMAL


def classificar_rede(rede, limites):
    """Sem internet já é crítico, nem olha o tempo do ping (igual ao fluxograma)."""
    if not rede["conectado"]:
        return CRITICO
    return classificar_uso(rede["ping_ms"], limites)


def montar_resultado(tipo, nome, valor, nivel):
    """Junta tudo o que o relatório vai precisar sobre um item."""
    return {
        "tipo": tipo,          # ram, cpu, rede ou disco
        "nome": nome,          # como o item aparece no relatório
        "valor": valor,        # o número medido (None se não deu para medir)
        "nivel": nivel,        # normal, alto ou critico
        "codigo": CODIGOS.get((tipo, nivel)),  # None quando está normal
    }


def analisar(dados):
    """Classifica cada item da coleta em normal, alto ou crítico. Não mede nada."""
    itens = []

    rede = dados["rede"]
    itens.append(montar_resultado(
        "rede", "Rede", rede["ping_ms"], classificar_rede(rede, LIMITES["rede"])
    ))

    itens.append(montar_resultado(
        "ram", "RAM", dados["ram_percent"],
        classificar_uso(dados["ram_percent"], LIMITES["ram"]),
    ))

    itens.append(montar_resultado(
        "cpu", "CPU", dados["cpu_percent"],
        classificar_uso(dados["cpu_percent"], LIMITES["cpu"]),
    ))

    # Cada disco é analisado separadamente: um disco cheio não deve
    # esconder nem ser escondido pelos outros.
    for disco in dados["discos"]:
        itens.append(montar_resultado(
            "disco", f"Disco {disco['nome']}", disco["livre_percent"],
            classificar_livre(disco["livre_percent"], LIMITES["disco"]),
        ))

    # Nome do computador e data passam adiante sem mudança, porque o
    # relatório só recebe o resultado da análise.
    return {
        "computador": dados["computador"],
        "data_hora": dados["data_hora"],
        "itens": itens,
    }


# ---------------------------------------------------------------------------
# Etapa 3: Relatório
# ---------------------------------------------------------------------------

# CSS embutido no próprio HTML, para o relatório abrir mesmo sem internet.
# Cores escolhidas com contraste suficiente entre texto e fundo.
CSS = """
body {
    margin: 0;
    padding: 32px 16px;
    background: #f4f5f7;
    color: #1f2328;
    font-family: "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    font-size: 16px;
    line-height: 1.5;
}
main { max-width: 760px; margin: 0 auto; }
h1 { font-size: 24px; margin: 0 0 4px; }
.info { color: #57606a; margin: 0 0 24px; }
.resumo {
    background: #ffffff;
    border: 1px solid #d0d7de;
    border-radius: 4px;
    padding: 16px 20px;
    margin-bottom: 24px;
    font-size: 18px;
    font-weight: 600;
}
.item {
    background: #ffffff;
    border: 1px solid #d0d7de;
    border-left-width: 5px;
    border-radius: 4px;
    padding: 14px 20px;
    margin-bottom: 12px;
}
.item.normal  { border-left-color: #1a7f37; }
.item.alto    { border-left-color: #bf8700; }
.item.critico { border-left-color: #cf222e; }
.linha { display: flex; align-items: center; gap: 16px; }
.nome  { font-weight: 600; flex: 1; }
.valor { font-variant-numeric: tabular-nums; }
.nivel {
    min-width: 72px;
    text-align: center;
    padding: 2px 10px;
    border-radius: 3px;
    font-size: 14px;
    font-weight: 600;
}
.nivel.normal  { background: #dafbe1; color: #116329; }
.nivel.alto    { background: #fff8c5; color: #6b4b00; }
.nivel.critico { background: #ffebe9; color: #a40e26; }
.detalhe { margin: 10px 0 0; }
.detalhe p { margin: 4px 0; }
footer { color: #57606a; font-size: 13px; margin-top: 24px; }
"""


def formatar_numero(valor):
    """Escreve o número no padrão brasileiro: 48,4 em vez de 48.4, e 60 em vez de 60.0."""
    if valor == int(valor):
        return str(int(valor))
    return f"{valor:.1f}".replace(".", ",")


def formatar_valor(item):
    """Transforma o número medido em texto para a pessoa ler."""
    if item["tipo"] == "rede":
        if item["valor"] is None:
            return "Sem internet"
        return f"{formatar_numero(item['valor'])} ms"
    if item["tipo"] == "disco":
        return f"{formatar_numero(item['valor'])}% livre"
    return f"{formatar_numero(item['valor'])}% em uso"


def texto_resumo(itens):
    """Conta quantos itens estão em alto ou crítico e escreve a frase do topo."""
    problemas = sum(1 for item in itens if item["nivel"] != NORMAL)
    if problemas == 0:
        return "Nenhum problema encontrado"
    if problemas == 1:
        return "1 problema encontrado"
    return f"{problemas} problemas encontrados"


def montar_item_html(item):
    """Monta o bloco de um item. Só mostra problema e sugestão se não estiver normal."""
    # No Windows o disco vem como "C:\", e a barra no fim só atrapalha a leitura.
    nome = html.escape(item["nome"].rstrip("\\"))
    nivel = item["nivel"]

    detalhe = ""
    if item["codigo"]:
        texto = TEXTOS[item["codigo"]]
        detalhe = (
            '<div class="detalhe">'
            f'<p><strong>Problema:</strong> {texto["problema"]}</p>'
            f'<p><strong>O que fazer:</strong> {texto["sugestao"]}</p>'
            "</div>"
        )

    return (
        f'<section class="item {nivel}">'
        '<div class="linha">'
        f'<span class="nome">{nome}</span>'
        f'<span class="valor">{formatar_valor(item)}</span>'
        f'<span class="nivel {nivel}">{NOMES_NIVEL[nivel]}</span>'
        "</div>"
        f"{detalhe}"
        "</section>"
    )


def montar_html(resultados):
    """Monta a página completa. Separada de gerar_relatorio() para poder ser testada
    sem criar arquivo nem abrir o navegador."""
    # html.escape evita que um nome de computador com caracteres como < ou &
    # quebre a página.
    computador = html.escape(resultados["computador"])
    data_hora = resultados["data_hora"].strftime("%d/%m/%Y às %H:%M")
    itens_html = "\n".join(montar_item_html(item) for item in resultados["itens"])

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Diagnóstico de {computador}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>Diagnóstico do computador</h1>
<p class="info">Computador: {computador} | Data: {data_hora}</p>
<div class="resumo">{texto_resumo(resultados["itens"])}</div>
{itens_html}
<footer>Gerado pelo Scanner de Diagnóstico de PC.</footer>
</main>
</body>
</html>
"""


def gerar_relatorio(resultados, abrir_navegador=True):
    """Salva o relatório em HTML na pasta relatorios/ e abre no navegador."""
    PASTA_RELATORIOS.mkdir(exist_ok=True)

    # A data e hora no nome do arquivo evitam apagar diagnósticos anteriores,
    # o que permite comparar o antes e o depois de um conserto.
    nome_arquivo = resultados["data_hora"].strftime("diagnostico_%Y-%m-%d_%H-%M-%S.html")
    caminho = PASTA_RELATORIOS / nome_arquivo
    caminho.write_text(montar_html(resultados), encoding="utf-8")

    if abrir_navegador:
        webbrowser.open(caminho.resolve().as_uri())

    return caminho


# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("Coletando dados (leva alguns segundos por causa da média da CPU)...")
    dados = coletar()
    resultados = analisar(dados)
    caminho = gerar_relatorio(resultados)
    print(texto_resumo(resultados["itens"]))
    print(f"Relatório salvo em: {caminho}")
