# FABRICA.md — análise e SOP do harness

## O software

Fábrica do Multiverso é um app Flutter (web, Android, desktop) que monta fichas de
Mutantes & Malfeitores 3e. Não tem API nem linha de comando; o estado é um único objeto
`Ficha` (`lib/script/ficha.dart`) serializado por `returnObjJson()`.

### Formato de dados

`.zip` com `ficha.json` + `imagem.jpg` (botão Salvar do app), ou o `ficha.json` sozinho.

```
pesonagem {nome, np}       # sic: "pesonagem" é a chave real
habilidades[]  {id: FOR..PRE, valor, bonus[], ausente}
defesas[]      {id: D001..D005, valor, bonus[], idHabi, idOpDefesa}
pericias[]     {id: P001.., valor, idHab, treinado, bonus[], classe}
vantagens[]    {id: V001.., graduado, graduacao, txtDec, addByPower, idOrigem, ...}
poderes[]      efeitos {e_id, class, graduacao, modificadores[], custo, idCriacao, opt[]?}
               ou PacotesEfeitos {efeitos[]}
complicacoes[] {titulo, desc}
progressao[]   {id, titulo, data, descricao, ativo, pp, np}
ofensiva       {desarmado, arremesso}
```

### Regras (motor)

- Custos: `Ficha.resumoPontos()` (habilidade 2/grad, defesa 1, perícia ½, vantagem 1, poderes por `CustoPoderes`).
- Orçamento: 15 PP × NP inicial + PP da progressão; NP atual = NP inicial + NP da progressão.
- Validação: `ValidaNpPersonagem.validacaoGeral()` (perícias ≤ NP+10, pares de defesas ≤ 2×NP,
  acerto+dano ≤ 2×NP, dependências de modificadores, orçamento, tetos de vantagens).

## Arquitetura do harness

| Camada | O que faz |
|---|---|
| `core/project.py` | lê/grava `.zip`/`.json` no formato do app |
| `core/session.py` | ficha aberta, desfazer/refazer (snapshots), status |
| `core/edicao.py` | atribuições diretas (sem custo envolvido) |
| `core/catalogo.py` | leitura de `assets/*.json` |
| `utils/fabrica_backend.py` | roda `dart/motor_cli_test.dart` com `flutter test` no projeto |
| `core/poderes.py` | traduz argumentos de poder (nomes de ação/alcance, `ID:grad:texto`, alvos) em ações do motor |
| `dart/motor_cli_test.dart` | ponte: `nova`, `normalizar`, `analisar`, `poder-novo`, `pacote-novo`, `poder-editar`, `poder-graduacao`, `poder-duplicar`, `vantagem-nova`, `pdf`, `importar-poder-supremo`, `lote` |

O runner é copiado para `<projeto>/.dart_tool/cli_anything_fabrica/` (ignorado pelo git) e recebe
o pedido por arquivo JSON (`FABRICA_CLI_REQ`), devolvendo a resposta em outro arquivo.
Assim nada é acrescentado à pasta `test/` do app e o `flutter test` normal não muda.

### Edição de poderes

`poder-editar` localiza o poder pelo `idCriacao` em qualquer nível da árvore de pacotes,
reinstancia a classe do efeito (`Efeito.init`) e aplica uma lista de ações com os métodos do
próprio app: `graduacao`, `acao`/`alcance`/`duracao` (`alteraAcao`… — o que o app recusa, a CLI
recusa com a regra), `reacao`, `ataque` (`definirComoAtaque`), `acerto`, `forca`, `resistido`,
`superado`, `condicao`, `grau_limitado`, `mod_add|rm|grad|texto`, `opt_add|rm|texto`,
`alvo_add|rm` (`EfeitoBonus.addBonus`/`returnBonusList`, que gravam os bônus na ficha),
`descricao`, `nome` e, em pacotes, `removivel`. Depois grava o custo dos pacotes acima.

- Pacotes novos seguem o aninhamento do app: Alternativos (E/D) aceitam só Ligados; Pacote de
  Efeitos e Equipamento aceitam Alternativos, Dinâmicos e Ligados; Ligados só efeitos.
- Efeitos de bônus dentro de arranjos (E, D, L) recebem o `idArranjo` do pacote
  (`PacotesEfeitos.addPoder`). Crescimento e Proteção refazem os bônus a cada graduação.
- `poder-duplicar` usa `AreaDeCopia` (copiar e colar do app): ids novos e bônus aplicados.
- `lote` roda várias operações num só `flutter test` (usado pelos testes; `"$N"` em
  `idCriacao`/`dentro` aponta para o poder criado pela operação N).

## SOP para agentes

1. `catalogo efeitos|modificadores|vantagens|opcoes` para descobrir ids.
2. `-f ficha.zip ficha nova` → edições → `ficha analisar --json` para ver pontos/erros.
3. `ficha validar --estrito` como verificação final; `exportar pdf` para o documento.
