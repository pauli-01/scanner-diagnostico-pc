# Scanner de Diagnóstico de PC

Um programa em Python que faz um check-up rápido do computador e gera um relatório fácil de entender, com o que está errado e o que fazer.

## A ideia

Numa oficina mecânica, o técnico liga um scanner no carro: o aparelho lê os sensores e mostra o que está fora do normal. Este projeto faz o mesmo com um PC. Ele mede a internet, a memória, o processador e os discos, compara cada valor com limites definidos e mostra o resultado em linguagem simples, sem códigos de erro, para que qualquer pessoa entenda.

O programa é dividido em três etapas independentes:

```python
dados = coletar()              # só mede, não decide nada
resultados = analisar(dados)   # só classifica: normal, alto ou crítico
gerar_relatorio(resultados)    # monta o HTML e abre no navegador
```

Separar medir de decidir facilita achar erros, mudar os limites e testar a análise com dados inventados, sem depender do estado real da máquina.

## Exemplo de relatório

Relatório gerado com dados de exemplo, simulando um computador sem internet, com a memória e o disco quase cheios:

![Relatório de exemplo](docs/relatorio-exemplo.png)

O relatório mostra:

- um resumo no topo com quantos problemas foram encontrados;
- uma linha por item, com o valor medido e o nível (Normal, Alto ou Crítico), escrito por extenso e com cor;
- para cada item com problema, o que está acontecendo e o que fazer;
- o nome do computador e a data do diagnóstico.

## Fluxograma

A lógica do programa foi desenhada antes no draw.io, e o código segue o fluxograma. O arquivo editável está em [fluxogramas/fluxograma-diagnostico.drawio](fluxogramas/fluxograma-diagnostico.drawio), com duas páginas: Coleta e Análise.

Para abrir, use o site [app.diagrams.net](https://app.diagrams.net) (Arquivo > Abrir).

<!-- Descomente depois de exportar as páginas do draw.io como PNG em docs/
![Fluxograma da coleta](docs/fluxograma-coleta.png)
![Fluxograma da análise](docs/fluxograma-analise.png)
-->

## O que é verificado

A coleta segue a ordem do fluxograma:

| Item   | Como é medido |
|--------|---------------|
| Rede   | Ping em 8.8.8.8 (DNS do Google). Se não responder, anota "sem internet" e segue, sem travar. |
| RAM    | Porcentagem de memória em uso. |
| CPU    | Uso médio do processador durante 3 segundos, para um pico momentâneo não virar alarme falso. |
| Discos | Espaço livre de cada partição. CD/DVD, partições sem permissão, partições de boot do Linux (/boot e /boot/efi) e imagens de pacotes snap (sempre 100% cheias) são ignorados. |

## Limites

| Item  | Normal            | Alto                  | Crítico                         |
|-------|-------------------|-----------------------|---------------------------------|
| RAM   | até 60% de uso    | de 60% a 80%          | acima de 80%                    |
| CPU   | até 60% de uso    | de 60% a 80%          | acima de 80%                    |
| Rede  | ping até 100 ms   | de 100 a 500 ms       | acima de 500 ms ou sem internet |
| Disco | 20% livre ou mais | entre 10% e 20% livre | menos de 10% livre              |

Valores exatamente na fronteira ficam no nível menos grave: 60% de RAM é normal e 80% é alto; 100 ms é normal e 500 ms é alto; 20% livre é normal e 10% livre é alto.

No disco a regra é invertida, porque o que importa é o espaço livre: quanto menos sobra, pior. Cada disco é analisado separadamente.

Os limites e os textos do relatório ficam em dicionários no topo de `diagnostico.py`, separados da lógica. Dá para ajustar uma regra trocando só um número.

## Como instalar e rodar

Requisitos: Python 3.8 ou mais novo (Windows, Linux ou macOS).

```bash
git clone https://github.com/pauli-01/scanner-diagnostico-pc.git
cd scanner-diagnostico-pc
pip install -r requirements.txt
python diagnostico.py
```

O programa leva uns 5 segundos, salva o relatório na pasta `relatorios/` e abre no navegador. O nome do arquivo tem data e hora, então um diagnóstico novo não apaga o anterior, e dá para comparar o antes e o depois de um atendimento.

No Windows, se o comando `python` não funcionar, use `py diagnostico.py`.

## Testes

Os testes conferem a função `analisar()` com dados inventados, incluindo todos os valores de fronteira, e verificam que o relatório não mostra códigos internos:

```bash
python -m unittest -v
```

Os testes usam o `unittest`, que já vem com o Python, então não precisam de nada instalado além do `psutil`.

## Estrutura

```
diagnostico.py        programa principal (coleta, análise e relatório)
test_diagnostico.py   testes da análise e do relatório
requirements.txt      dependência (psutil)
fluxogramas/          fluxogramas em draw.io
docs/                 imagens do README
relatorios/           relatórios gerados (não vão para o Git)
```

## Próximos passos

- **GPU**: uso e temperatura da placa de vídeo. Ficou fora da primeira versão porque cada fabricante funciona de um jeito e muitos PCs só têm vídeo integrado.
- **Saúde do disco (SMART)**: avisar quando um HD ou SSD está perto de falhar.
- **Atualizações pendentes do Windows**.
- **Programas que iniciam com o sistema**: uma causa comum de PC lento.
- **Gerar um .exe com PyInstaller**: para rodar em qualquer PC Windows sem instalar o Python.
