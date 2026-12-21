#!/usr/bin/env bash
# Herói NP 10 que usa todos os recursos de poder da CLI: pacotes (arranjo,
# ligados, equipamento, removível), efeitos de bônus com alvos, Proteção,
# parâmetros de ataque, ação/alcance/duração, modificadores e opções
# editados depois de criados, e duplicação.
# O arquivo gerado abre e é editável no app (Upload).
# Uso: ./poderes_completos.sh [arquivo.zip]
set -euo pipefail
F="${1:-vortice.zip}"
C="cli-anything-fabrica -f $F"

$C ficha nova -n "Vórtice" --np 10
$C habilidade definir Força 2
$C habilidade definir Vigor 4
$C habilidade definir Agilidade 3
$C habilidade definir Destreza 4
$C habilidade definir Luta 4
$C habilidade definir Prontidão 2
$C defesa definir Esquiva 5
$C defesa definir Aparar 6
$C defesa definir Vontade 8
$C pericia definir Percepção 6
$C vantagem adicionar "Equipamento" -g 3

# Efeitos de bônus: alvos escolhidos e Proteção (bônus na Resistência)
$C poder adicionar "Habilidade Aumentada" -n "Corpo Denso" -a FOR:4 -a VIG:2
$C poder adicionar Proteção -n "Pele de Tempestade" -g 4
$C poder adicionar "Perícia Aumentada" -n "Olhos do Vento" -a Percepção:4

# Arranjo de efeitos alternativos com ataques configurados
$C poder pacote novo alternativo -n "Controle de Ventos"
$C poder adicionar Dano -n "Rajada de Vento" -g 8 --dentro "Controle de Ventos" -m "Área:1:cone"
$C poder editar "Rajada de Vento" --alcance distancia --acerto 2
$C poder modificador grad "Rajada de Vento" Área 2
$C poder adicionar Aflição -n "Sufocar" -g 8 --dentro "Controle de Ventos"
$C poder editar Sufocar --alcance distancia --resistido Fortitude --superado Fortitude \
    --grau-limitado sem-terceiro --condicao "1:Tonto" --condicao "2:Atordoado"
$C poder duplicar "Rajada de Vento" -n "Lâmina de Ar"
$C poder modificador rm "Lâmina de Ar" Área
$C poder modificador add "Lâmina de Ar" Penetrante -g 8
$C poder graduacao "Lâmina de Ar" 10

# Efeitos ligados dentro do arranjo
$C poder pacote novo ligado -n "Ciclone" --dentro "Controle de Ventos"
$C poder adicionar Dano -n "Turbilhão" -g 5 --dentro Ciclone
$C poder adicionar "Mover Objetos" -n "Arrastar" -g 5 --dentro Ciclone

# Movimento e sentidos com opções editadas depois
$C poder adicionar Voo -n "Correntes de Ar" -g 6
$C poder adicionar Imunidade -n "Pulmões de Tempestade" -o OP05
$C poder opcao add "Pulmões de Tempestade" "Condição ambiental" -t "frio e vendavais"

# Ataque que dispara como reação
$C poder adicionar Dano -n "Contra-rajada" -g 4
$C poder editar "Contra-rajada" --acao reacao --reacao "quando atingido corpo a corpo"

# Pacote removível e equipamento
$C poder pacote novo pacote -n "Manto Estático" --removivel removivel
$C poder adicionar "Defesa Aumentada" -n "Desvio" --dentro "Manto Estático" -a Esquiva:2
$C poder pacote novo equipamento -n "Comunicador"
$C poder adicionar Comunicação -n "Rádio" -g 2 --dentro Comunicador

$C complicacao adicionar "Motivação" "Proteger a costa das tempestades"
$C poder listar
$C ficha analisar
$C ficha validar --estrito
