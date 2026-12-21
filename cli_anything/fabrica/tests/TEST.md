# TEST.md — cli-anything-fabrica

## Plano

| Arquivo | Testes | Escopo |
|---|---|---|
| `test_core.py` | 51 | unidades com dados sintéticos, sem Flutter |
| `test_full_e2e.py` | 23 | motor real do app (flutter test) + comando instalado via subprocess |

### Unidades (`test_core.py`)

- **project**: ida e volta `.zip`/`.json`, imagem no zip, nome com aspas, estrutura inválida,
  portfólio do Poder Supremo recusado com instrução, resumo contando efeitos dentro de pacotes.
- **edicao**: busca por id/nome/prefixo sem acento, ambiguidade, valores inválidos, habilidade ausente,
  Resistência não comprável, vantagens (graduar, remover, concedidas por poder protegidas),
  poderes (índices em pacotes, remoção limpando bônus e vantagens concedidas, renomear),
  complicações, progressão (ids únicos, limites, descrição truncada em 500), ofensiva.
- **sessão**: desfazer/refazer, refazer limpo após nova edição, 50 desfazeres seguidos,
  substituição da ficha pelo motor com desfazer, salvar/reabrir.
- **catálogo/backend**: busca em catálogos sintéticos, localização do projeto, instalação do runner,
  erro claro sem Flutter.

### E2E (`test_full_e2e.py`)

- Motor: ficha nova no formato do app, análise de ficha em branco (0/150 PP), operação inválida.
- **Herói completo**: nova → habilidades/defesa/perícia → poder Dano 10 com Área → vantagem →
  análise (custos por módulo conferidos) → vantagem acima do limite de ataque gera erro →
  `validar --estrito` sai com 2 → regraduação recalcula custo → PDF (`%PDF-`) → zip conferido.
- Perícia acima de NP+10, orçamento estourado, progressão somando NP/PP e desativação.
- Importação do Poder Supremo (fixture do app) e análise do resultado.
- `normalizar` preserva dados; remover/listar poderes; complicações.
- Erros claros com código 1; REPL com desfazer e salvar; catálogo real; efeitos com opções
  (Imunidade soma opções na graduação; Transformar define o custo-base).

### Poderes (itens 1–7)

- **Unidades** (`TestPoderes`): nomes de ação/alcance/duração (com e sem acento ou número),
  tipos de pacote e removível, salvamento canônico, `GRAU:TEXTO`, ordem das ações de
  `poder editar`, `-m ID:GRAD:TEXTO` por id ou nome, opções e alvos por nome, resumo.
- **Motor** (`TestPoderesMotor`, um `lote` só): arranjo com efeito e Defesa Aumentada
  (`idArranjo`), regraduação interna, Proteção 6→8 na Resistência, Perícia Aumentada (½ PP por
  graduação), Vantagem Aumentada concedendo a vantagem, duplicação de pacote com ids novos;
  ficha gerada passa por `normalizar` (reInit do app) sem nenhuma diferença.
- **CLI** (`TestPoderesCli`, um teste por item):
  1. pacotes: alternativo, ligado aninhado, recusa de aninhamento, efeito como destino,
     removível (−1 a cada 5) e custos no `listar`/`analisar`;
  2. graduação dentro de pacote recalcula efeito e arranjo; pacote recusa graduação;
  3. alvos: Habilidade Aumentada `-a`, `alvo rm`, Proteção acompanha a graduação, Perícia
     Aumentada, recusa de alvo em Proteção, totais no `analisar`;
  4. acerto, Baseado em Força, Fortitude, Aflição (grau limitado, condições, salvamento e
     superação), efeito pessoal como ataque e as recusas do motor;
  5. alcance, ação Reação com gatilho, duração inválida recusada, Proteção sustentada;
  6. modificadores: grad, add, texto, rm, limite e duplicado; opções add/rm;
  7. duplicar no mesmo lugar, dentro de pacote, para a raiz e pacote inteiro, com ids únicos e
     bônus ligados ao arranjo certo.

Rodar:

```bash
CLI_ANYTHING_FORCE_INSTALLED=1 python -m pytest cli_anything/fabrica/tests/ -v -s
```

## Resultado

Rodada em 2026-12-21 (Windows, Flutter local), branch `melhoria-poderes`:

```
test_core.py       51 passed
test_full_e2e.py   22 passed, 1 failed (test_repl_desfazer, ver abaixo)
================== 1 failed, 73 passed in 844.73s (0:14:04) ===================
```

`test_repl_desfazer` falha só neste ambiente: o `prompt_toolkit` levanta
`NoConsoleScreenBufferError` porque o processo não tem console do Windows (terminal do agente).
O erro nasce em `repl_skin.create_prompt_session()`, que estas mudanças não tocam; rode-o
num console real (`cmd.exe`/Windows Terminal) para confirmar.

## Lacunas de cobertura

- A marca "dinâmico" por efeito em arranjos dinâmicos não é editada pela CLI.
- O PDF é verificado por assinatura e tamanho, não pelo conteúdo visual.
