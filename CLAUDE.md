# Scanner de Diagnóstico de PC

## O que é o projeto

Um programa em Python que faz um "check-up" do computador, como um scanner de oficina mecânica faz com um carro. Ele mede o estado da máquina, identifica o que está com problema e gera um relatório fácil de entender, com o que está errado e o que fazer.

É um projeto de portfólio para o GitHub. O autor é estudante do 1º ano de Ciência da Computação e quer trabalhar com suporte de TI / help desk. O código precisa ser limpo, organizado e fácil de explicar numa entrevista.

## Como trabalhar comigo

- Responda sempre em português do Brasil.
- Explique as decisões em linguagem simples, como para um estudante do 1º ano.
- Vá por partes: primeiro a coleta, depois a análise, depois o relatório. Mostre cada parte funcionando antes de seguir.
- Comente o código em português, explicando o porquê de cada parte, sem comentar o óbvio.
- Não use travessão (em dash) nem emoji, nem no código, nem no relatório, nem no README.

## Estrutura do programa

O programa tem três etapas separadas, cada uma numa função:

```
dados = coletar()              # só mede, não decide nada
resultados = analisar(dados)   # só classifica: normal, alto ou crítico
gerar_relatorio(resultados)    # monta o HTML e abre no navegador
```

A coleta não pode classificar nada, e a análise não pode medir nada. Essa separação é importante: facilita achar erros, mudar os limites e testar a análise com dados inventados.

Os limites e os textos de problema e sugestão ficam em tabelas (dicionários) no topo do arquivo, separados da lógica, para serem fáceis de alterar.

Preferência: tudo em um único arquivo `diagnostico.py`, se ficar organizado. Se crescer demais, pode dividir em módulos, mas explique o motivo.

Biblioteca principal: `psutil`. Evite dependências desnecessárias.

## Etapa 1: Coleta

Ordem da coleta (igual ao fluxograma):

1. **Rede**: fazer ping em 8.8.8.8.
   - Se respondeu: anotar "conectado" e o tempo de resposta em ms.
   - Se não respondeu: anotar "sem internet". O programa não pode travar nem dar erro, só anota e segue.
2. **RAM**: medir o uso em %.
3. **CPU**: medir o uso em %. Usar a **média de alguns segundos** (por exemplo, `psutil.cpu_percent(interval=3)`), e não uma leitura instantânea, que pode dar um pico falso.
4. **Discos**: para cada disco/partição do computador (laço), medir o espaço livre em %.
   - Ignorar partições que não dão para ler (drive de CD vazio, partições do sistema sem permissão) sem travar o programa.

Fora da primeira versão: **GPU**. Cada fabricante funciona de um jeito e muitos PCs só têm vídeo integrado. Fica nos "próximos passos" do README.

## Etapa 2: Análise

Três níveis para todos os itens: **normal**, **alto** e **crítico**.

Sempre testar primeiro o caso mais grave (crítico), depois o alto, senão é normal.

| Item  | Normal              | Alto               | Crítico                            |
|-------|---------------------|--------------------|------------------------------------|
| RAM   | até 60% de uso      | de 60% a 80%       | acima de 80%                       |
| CPU   | até 60% de uso      | de 60% a 80%       | acima de 80%                       |
| Rede  | ping até 100 ms     | de 100 a 500 ms    | acima de 500 ms ou sem internet    |
| Disco | 20% livre ou mais   | entre 10% e 20% livre | menos de 10% livre              |

Atenção no disco: a regra é invertida, porque o que importa é o espaço **livre**. Cada disco é analisado separadamente.

Na rede: primeiro verificar se tem internet. Sem internet já é crítico, nem olha o tempo do ping.

## Etapa 3: Relatório

Formato: arquivo HTML, que **abre sozinho no navegador** depois de gerado.

### Regra principal: sem códigos de erro na tela

O relatório é para qualquer pessoa, não só para técnicos. **Não mostrar códigos** como "RAM-02". Em vez disso, mostrar o problema em linguagem simples e o que fazer.

Internamente, o código pode usar identificadores (RAM-01, RAM-02 etc.) para organizar a tabela de textos, mas eles não aparecem no relatório.

### O que o relatório mostra

1. **Resumo no topo**: quantos problemas foram encontrados, por exemplo "2 problemas encontrados" ou "Nenhum problema encontrado".
2. **Uma linha por item** (RAM, CPU, Rede e cada disco), com:
   - o nome do item
   - o valor medido (ex.: "87%", "45 ms", "C: 8% livre")
   - o nível, com cor: verde para normal, amarelo para alto, vermelho para crítico
   - se for alto ou crítico: o **problema** explicado em linguagem simples e a **sugestão** do que fazer
3. Data e hora do diagnóstico e o nome do computador.

Exemplo de como um item com problema deve aparecer:

> **RAM: 87% (crítico)**
> Problema: a memória está quase toda ocupada, e o computador pode travar ou ficar lento.
> O que fazer: feche programas que não está usando e veja no Gerenciador de Tarefas o que está consumindo mais.

### Textos de problema e sugestão

| Id interno | Item  | Nível   | Problema (linguagem simples) | O que fazer |
|------------|-------|---------|------------------------------|-------------|
| RAM-01 | RAM   | Alto    | A memória está bastante ocupada, e o computador pode começar a ficar lento. | Feche programas que não está usando. |
| RAM-02 | RAM   | Crítico | A memória está quase toda ocupada, e o computador pode travar ou ficar muito lento. | Veja no Gerenciador de Tarefas o que está consumindo mais memória. Se acontecer sempre, considere aumentar a RAM. |
| CPU-01 | CPU   | Alto    | O processador está trabalhando bastante, e o computador pode responder mais devagar. | Veja no Gerenciador de Tarefas qual programa está usando mais o processador. |
| CPU-02 | CPU   | Crítico | O processador está sobrecarregado, e o computador pode travar. | Encerre programas travados. Se continuar, verifique superaquecimento e faça uma verificação de vírus. |
| NET-01 | Rede  | Alto    | A conexão está lenta, e sites e chamadas de vídeo podem demorar ou travar. | Aproxime-se do roteador ou use cabo. Se não resolver, reinicie o roteador. |
| NET-02 | Rede  | Crítico | O computador está sem internet ou com uma conexão muito lenta. | Verifique o cabo ou o Wi-Fi e reinicie o roteador. |
| DSK-01 | Disco | Alto    | O disco está ficando cheio, e o computador pode ficar mais lento. | Limpe arquivos temporários e esvazie a lixeira. |
| DSK-02 | Disco | Crítico | O disco está quase cheio, e atualizações podem falhar e o computador pode travar. | Remova programas que não usa e mova arquivos grandes para outro disco ou para a nuvem. |

### Visual do relatório

- Simples, limpo e profissional, como uma ferramenta de trabalho.
- Sem cara de "gerado por IA": nada de gradientes chamativos ou roxos, botões em formato de pílula, sombras fortes, emoji ou animações.
- Boa legibilidade: contraste de cor adequado e não depender só da cor para mostrar o nível (escrever "Normal", "Alto" ou "Crítico" junto).
- Tudo dentro do próprio HTML (CSS embutido), sem depender de internet para abrir.

## Testes

Criar testes simples para a função `analisar()`, passando dados inventados e conferindo o resultado. Exemplos:
- RAM 90% deve dar crítico
- RAM 70% deve dar alto
- RAM 40% deve dar normal
- Disco com 5% livre deve dar crítico
- Sem internet deve dar crítico

Testar os valores de fronteira também (exatamente 60%, 80%, 100 ms, 500 ms, 10% e 20% livre) e explicar em qual nível cada um cai.

## README do GitHub

No final, criar um `README.md` com:
- o que o projeto faz e a ideia do "scanner de carro"
- um print do relatório
- o fluxograma (imagem exportada do draw.io, se estiver na pasta)
- como instalar e rodar
- a tabela de limites
- próximos passos: GPU, saúde do disco (SMART), atualizações pendentes do Windows, programas que iniciam com o sistema, gerar um .exe com PyInstaller

## Fluxograma

Se houver um arquivo `fluxograma-diagnostico.png` ou `.drawio` na pasta, ele é a referência da lógica. O código deve seguir o fluxograma.
