# cli-anything-fabrica

Interface de linha de comando para o **[Fábrica do Multiverso](https://github.com/B0yEditi0n/fabrica_do_multiverso)**,
o app de fichas de **Mutantes & Malfeitores 3ª edição**. Construída no padrão
[CLI-Anything](https://github.com/HKUDS/CLI-Anything): pensada tanto para pessoas no terminal quanto
para agentes de IA (saída `--json`, erros previsíveis, `SKILL.md`).

```
$ cli-anything-fabrica -f aurora.zip ficha analisar
Aurora — NP 10 · Iniciativa +4

Módulo       PP
───────────  ──
Habilidades  40
Defesas      16
Pericias     7
Vantagens    2
Poderes      13

Total 78 / 150 disponíveis (restam 72) · Equipamento 0/0
...
✓ Ficha dentro das regras
```

## Sumário

- [Como funciona](#como-funciona)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Guia rápido](#guia-rápido)
- [Referência de comandos](#referência-de-comandos)
- [Modo interativo (REPL)](#modo-interativo-repl)
- [Uso por agentes de IA](#uso-por-agentes-de-ia)
- [Formato da ficha](#formato-da-ficha)
- [Testes](#testes)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Limitações](#limitações)

## Como funciona

O Fábrica do Multiverso é um app Flutter sem API própria. Esta CLI **não reimplementa as regras**:
tudo que envolve regra roda no código Dart do próprio app (`lib/script`) e usa os catálogos dele
(`assets/`):

| Operação | Onde roda |
|---|---|
| Custo de poderes, pontos por módulo, iniciativa | motor do app |
| Validação (limites de NP, orçamento, vantagens) | motor do app |
| Criação de poderes e vantagens a partir do catálogo | motor do app |
| PDF da ficha (mesmo layout do app) | motor do app |
| Importação de portfólio do Poder Supremo | motor do app |
| Graduações, nome, NP, complicações, progressão | Python (edição direta do JSON) |

A ponte é o arquivo `cli_anything/fabrica/dart/motor_cli_test.dart`, executado com `flutter test`
dentro do projeto do app. Ele é copiado para `.dart_tool/cli_anything_fabrica/` (ignorado pelo git),
então o repositório do app não é alterado.

Os arquivos lidos e gravados são os mesmos do app: `.zip` (`ficha.json` + `imagem.jpg`) ou `.json`.
Dá para criar uma ficha na CLI e abri-la no app, e vice-versa.

## Requisitos

- **Python 3.10+**
- **Flutter SDK** no `PATH` (ou a variável `FABRICA_FLUTTER=/caminho/para/flutter`)
- Uma cópia do **projeto do app**:

  ```bash
  git clone https://github.com/B0yEditi0n/fabrica_do_multiverso
  cd fabrica_do_multiverso && flutter pub get
  ```

A CLI encontra o app, nesta ordem: opção `--projeto`, variável `FABRICA_PROJETO`, pasta atual (ou
acima), ou uma pasta `fabrica_do_multiverso` ao lado deste repositório.

```
desenvolvimento/
├── cli-anything-fabrica/      ← este repositório
└── fabrica_do_multiverso/     ← o app (detectado automaticamente)
```

## Instalação

```bash
git clone <url-deste-repositório> cli-anything-fabrica
cd cli-anything-fabrica
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'

cli-anything-fabrica --help
```

> A primeira chamada ao motor compila o app para testes (~40 s). As seguintes levam ~5 s.

## Guia rápido

Com `-f ARQUIVO`, cada comando abre a ficha, aplica a alteração e salva no mesmo arquivo.

```bash
F=aurora.zip

# Criar
cli-anything-fabrica -f $F ficha nova -n "Aurora" --np 10

# Habilidades, defesas e perícias (id ou nome, sem precisar de acento)
cli-anything-fabrica -f $F habilidade definir Luta 6
cli-anything-fabrica -f $F habilidade definir FOR 4
cli-anything-fabrica -f $F defesa definir Esquiva 6
cli-anything-fabrica -f $F pericia definir percepcao 8

# Descobrir ids nos catálogos do app
cli-anything-fabrica catalogo efeitos dano
cli-anything-fabrica catalogo modificadores -e E013
cli-anything-fabrica catalogo opcoes Imunidade
cli-anything-fabrica catalogo vantagens ataque

# Poderes e vantagens
cli-anything-fabrica -f $F poder adicionar Dano -n "Rajada Solar" -g 10 -m E049
cli-anything-fabrica -f $F poder adicionar Imunidade -n "Corpo Solar" -o OP01 -o OP02
cli-anything-fabrica -f $F poder adicionar Transformar -g 3 -o "OP01:Pedra em ouro"
cli-anything-fabrica -f $F poder editar "Rajada Solar" --alcance distancia --acerto 2 --resistido Fortitude
cli-anything-fabrica -f $F poder modificador add "Rajada Solar" Penetrante -g 5
cli-anything-fabrica -f $F poder adicionar "Habilidade Aumentada" -n "Força Solar" -a FOR:4
cli-anything-fabrica -f $F poder adicionar Proteção -g 6

# Pacotes: arranjo de efeitos alternativos com efeitos dentro
cli-anything-fabrica -f $F poder pacote novo alternativo -n "Arsenal Solar"
cli-anything-fabrica -f $F poder adicionar Dano -n "Lança" -g 10 --dentro "Arsenal Solar"
cli-anything-fabrica -f $F poder duplicar "Lança" -n "Lança Fria"
cli-anything-fabrica -f $F poder graduacao 0.1 8
cli-anything-fabrica -f $F vantagem adicionar "Ataque Corpo-a-Corpo" -g 2

# Complicações e progressão
cli-anything-fabrica -f $F complicacao adicionar "Motivação" "Proteger a cidade"
cli-anything-fabrica -f $F progressao adicionar "Sessão 1" --pp 5 --np 1

# Conferir e exportar
cli-anything-fabrica -f $F ficha analisar
cli-anything-fabrica -f $F ficha validar --estrito
cli-anything-fabrica -f $F exportar pdf aurora.pdf --tema Claro

# Importar do Poder Supremo
cli-anything-fabrica importar poder-supremo portfolio.json -i 0 -o convertido.zip
```

Um roteiro completo está em [`examples/criar_heroi.sh`](examples/criar_heroi.sh).

## Referência de comandos

Comandos marcados com **\*** usam o motor do app (Flutter).

### Opções globais

| Opção | Descrição |
|---|---|
| `-f, --ficha ARQ` | Ficha a abrir; cada alteração é salva nela |
| `--json` | Saída JSON |
| `--projeto PASTA` | Pasta do app `fabrica_do_multiverso` |
| `--version` | Versão |

### `ficha`

| Comando | Descrição |
|---|---|
| `nova [-n NOME] [--np N] [-o ARQ]` \* | Ficha em branco |
| `abrir ARQ` / `salvar [ARQ]` / `fechar [--forcar]` | Ciclo de vida (útil no REPL) |
| `info` | Resumo rápido (sem motor) |
| `mostrar` | JSON completo |
| `analisar` \* | Pontos por módulo, totais de habilidades e defesas, iniciativa, NP atual, erros |
| `validar [--estrito]` \* | Só os erros; com `--estrito` sai com código 2 se houver |
| `normalizar` \* | Regrava no formato canônico do app |
| `imagem ARQ` | Retrato do personagem (vai no `.zip` e no PDF) |

### Personagem e atributos

| Comando | Descrição |
|---|---|
| `personagem nome NOME` / `personagem np N` | Nome e NP inicial |
| `habilidade listar` / `definir HAB N` / `ausente HAB [--nao]` | FOR VIG AGI DES LUT INT PRO PRE |
| `defesa listar` / `definir DEF N` | Esquiva, Aparar, Fortitude, Vontade (Resistência é derivada) |
| `pericia listar [--treinadas]` / `definir PER N` | Perícias |

### Vantagens e poderes

| Comando | Descrição |
|---|---|
| `vantagem listar` | Vantagens da ficha |
| `vantagem adicionar VANT [-g N] [-t TEXTO]` \* | Do catálogo (id ou nome) |
| `vantagem remover VANT` / `graduar VANT N` | |
| `poder listar` / `mostrar REF` | REF = índice (`0`, `1.2` em pacotes), nome ou `idCriacao` |
| `poder adicionar EFEITO [-n NOME] [-g N] [-m MOD[:GRAD[:TEXTO]]]… [-o OPCAO[:TEXTO]]… [-a ALVO[:VALOR]]… [--dentro PACOTE] [-d DESC]` \* | Novo efeito (na lista principal ou dentro de um pacote) |
| `poder graduacao REF N` \* | Regradua em qualquer nível (também dentro de pacotes); Crescimento e Proteção atualizam os bônus |
| `poder editar REF [--acao A] [--alcance A] [--duracao D] [--reacao TEXTO] [--ataque/--sem-ataque] [--acerto N] [--forca/--sem-forca] [--resistido DEF] [--superado DEF] [--condicao GRAU:TEXTO]… [--grau-limitado L]` \* | Ação, alcance, duração e parâmetros de ataque, com as regras do editor do app |
| `poder pacote novo TIPO [-n NOME] [--dentro PACOTE] [--removivel R]` \* | TIPO = `pacote`, `equipamento`, `alternativo`, `dinamico`, `ligado` |
| `poder pacote removivel PACOTE R` \* | R = `nao`, `removivel`, `facilmente` (só Pacote de Efeitos) |
| `poder modificador add REF MOD [-g N] [-t TEXTO]` / `rm REF MOD` / `grad REF MOD N` / `texto REF MOD TEXTO` \* | Extras e falhas de um efeito existente (id ou nome) |
| `poder opcao add REF OPCAO [-t TEXTO]` / `rm REF OPCAO` / `texto REF OPCAO TEXTO` \* | Opções de Imunidade, Sentidos, Ambiente… |
| `poder alvo add REF ALVO [VALOR]` / `rm REF ALVO` \* | Alvos de Habilidade, Defesa, Perícia e Vantagem Aumentada |
| `poder duplicar REF [--dentro PACOTE \| --raiz] [-n NOME]` \* | Copia efeito ou pacote com ids novos e bônus aplicados |
| `poder remover REF` | Remove, junto com os bônus e vantagens que ele concedia |
| `poder renomear REF NOME` / `descrever REF TEXTO` | |

### Demais

| Comando | Descrição |
|---|---|
| `complicacao listar` / `adicionar TITULO [DESC]` / `remover I` | Complicações |
| `progressao listar` / `adicionar TITULO [--pp N] [--np N] [--data AAAA-MM-DD] [-d DESC]` | Diário de sessões |
| `progressao remover I` / `ativar I [--nao]` | |
| `ofensiva [--desarmado/--sem-desarmado] [--arremesso/--sem-arremesso]` | Ataques básicos |
| `catalogo efeitos [BUSCA]` / `opcoes EFEITO` / `modificadores [BUSCA] [-e EFEITO]` / `vantagens [BUSCA]` / `pericias` | Catálogos do app |
| `exportar pdf ARQ [--tema Padrão\|Claro]` \* / `json ARQ` / `zip ARQ` | Exportação |
| `importar poder-supremo ARQ [-i N] [-o ARQ]` \* | Converte portfólio do Poder Supremo |
| `sessao status` / `desfazer` / `refazer` / `historico` | Estado e histórico |

## Modo interativo (REPL)

Sem subcomando, a CLI abre um prompt com histórico, desfazer e refazer:

```
$ cli-anything-fabrica
◆ fabrica ❯ ficha abrir aurora.zip
◆ fabrica [Aurora] ❯ habilidade definir FOR 9
◆ fabrica [Aurora*] ❯ personagem np 12
◆ fabrica [Aurora*] ❯ desfazer
desfeito: NP = 12
◆ fabrica [Aurora*] ❯ ficha salvar
◆ fabrica [Aurora] ❯ sair
```

O `*` indica alterações não salvas. `ajuda` lista os comandos; `sair!` sai descartando as alterações.

## Uso por agentes de IA

- Use sempre `--json`. Sucesso: objeto ou lista JSON, código **0**. Erro: `{"erro": "..."}`, código **1**.
- `ficha validar --estrito` devolve código **2** quando a ficha fere as regras; os motivos estão em `erros[].msg`.
- Consulte `catalogo …` antes de adicionar poderes ou vantagens.
- O skill para agentes está em [`skills/cli-anything-fabrica/SKILL.md`](skills/cli-anything-fabrica/SKILL.md)
  (uma cópia vai junto com o pacote instalado).

```bash
cli-anything-fabrica --json -f heroi.zip ficha analisar | jq '.pontos.restante, .erros'
```

## Formato da ficha

```text
pesonagem      {nome, np}                       # "pesonagem" é a chave real usada pelo app
habilidades[]  {id, nome, valor, bonus[], ausente}
defesas[]      {id, nome, valor, bonus[], idHabi, idOpDefesa}
pericias[]     {id, nome, valor, idHab, treinado, bonus[], classe}
vantagens[]    {id, nome, graduado, graduacao, txtDec, addByPower, idOrigem, ...}
poderes[]      {e_id, nome, efeito, class, graduacao, modificadores[], custo, idCriacao, opt[]?}
               ou {class: "PacotesEfeitos", efeitos[]}
complicacoes[] {titulo, desc}
progressao[]   {id, titulo, data, descricao, ativo, pp, np}
ofensiva       {desarmado, arremesso}
```

Regras principais aplicadas pelo motor:

- Orçamento: 15 PP × NP inicial + PP da progressão. NP atual = NP inicial + NP da progressão.
- Custos: habilidade 2 PP/graduação, defesa 1, perícia ½ (arredondando para cima), vantagem 1, poderes conforme efeito e modificadores.
- Limites: perícia ≤ NP + 10; Esquiva/Aparar + Resistência ≤ 2 × NP; Fortitude + Vontade ≤ 2 × NP;
  acerto + dano ≤ 2 × NP (Perto: Luta + Ataque Corpo-a-Corpo; À Distância: Destreza + Ataque à Distância).

Mais detalhes em [`FABRICA.md`](FABRICA.md).

## Testes

```bash
export FABRICA_PROJETO=../fabrica_do_multiverso   # se não for detectado sozinho
CLI_ANYTHING_FORCE_INSTALLED=1 python -m pytest cli_anything/fabrica/tests/ -v
```

- `test_core.py`: 41 testes de unidade com dados sintéticos, sem Flutter.
- `test_full_e2e.py`: 14 testes de ponta a ponta com o motor real e o comando instalado (~3 min).
  Sem o Flutter ou o app eles **falham** em vez de serem pulados, como pede o CLI-Anything.

Plano e último resultado: [`cli_anything/fabrica/tests/TEST.md`](cli_anything/fabrica/tests/TEST.md).

## Estrutura do projeto

```
cli-anything-fabrica/
├── README.md                      # este arquivo
├── FABRICA.md                     # análise do app e procedimento do harness
├── setup.py                       # pacote cli-anything-fabrica
├── examples/criar_heroi.sh        # roteiro de exemplo
├── skills/cli-anything-fabrica/SKILL.md
└── cli_anything/                  # namespace (sem __init__.py)
    └── fabrica/
        ├── fabrica_cli.py         # comandos Click + REPL
        ├── core/
        │   ├── project.py         # leitura/gravação .zip/.json
        │   ├── session.py         # ficha aberta, desfazer/refazer
        │   ├── edicao.py          # edições diretas
        │   ├── poderes.py         # argumentos de poder → ações do motor
        │   └── catalogo.py        # catálogos em assets/
        ├── utils/
        │   ├── fabrica_backend.py # chama o motor via flutter test
        │   └── repl_skin.py       # visual padrão do CLI-Anything
        ├── dart/motor_cli_test.dart
        ├── skills/SKILL.md
        └── tests/                 # test_core.py, test_full_e2e.py, TEST.md
```

## Limitações

- A marca "dinâmico" de cada efeito dentro de um arranjo dinâmico (fichas importadas do
  Poder Supremo) não é editada pela CLI; sem a marca, todos os efeitos contam como dinâmicos,
  como no app.
- Formas (pacote tipo `F`) não são criadas, como no app; as que vierem de importação são lidas.
- Cada comando que usa o motor leva alguns segundos, porque abre o `flutter test`.

## Créditos

- App: [Fábrica do Multiverso](https://github.com/B0yEditi0n/fabrica_do_multiverso)
- Metodologia e `repl_skin.py`: [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything)
