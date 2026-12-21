"""Tradução dos argumentos de poder da CLI para as ações do motor.

Nada de regra de custo aqui: este módulo só resolve nomes (ação, alcance,
modificador, alvo…) para os ids e números que o motor do app entende, e
monta a lista de ações de `poder-editar` (ver dart/motor_cli_test.dart,
_aplicaAcao). Quem decide se a alteração é permitida é o motor.
"""

from __future__ import annotations

from pathlib import Path

from cli_anything.fabrica.core import catalogo as cat
from cli_anything.fabrica.core.edicao import EdicaoError, _acha, _norm

ACOES = {"nenhuma": 0, "padrao": 1, "movimento": 2, "livre": 3, "reacao": 4}
ALCANCES = {"pessoal": 0, "perto": 1, "distancia": 2, "a distancia": 2, "percepcao": 3}
DURACOES = {"permanente": 0, "instantaneo": 1, "concentracao": 2,
            "sustentado": 3, "continuo": 4}

# Limitação de grau da Aflição (EfeitoAflicao.setLimiteGrau)
GRAUS_LIMITADOS = {"nenhum": 0, "sem-terceiro": 1, "so-primeiro": 2, "so-terceiro": 3}

SALVAMENTOS = ("Esquiva", "Aparar", "Fortitude", "Resistência", "Vontade")

# Pacotes (assets/poderes/pacotes.json)
PACOTES = {
    "pacote": "P001", "equipamento": "P002", "alternativo": "P003",
    "dinamico": "P004", "ligado": "P005",
}
REMOVIVEL = {"nao": 0, "0": 0, "removivel": 1, "1": 1, "facilmente": 2, "2": 2}


def _escolha(valor, tabela: dict, rotulo: str) -> int:
    texto = _norm(valor).replace("_", " ").replace("-", " ")
    if texto.isdigit() and int(texto) in tabela.values():
        return int(texto)
    if texto in tabela:
        return tabela[texto]
    opcoes = ", ".join(k for k in tabela if " " not in k)
    raise EdicaoError(f"{rotulo} '{valor}' inválido(a). Opções: {opcoes}")


def acao(valor) -> int:
    return _escolha(valor, ACOES, "Ação")


def alcance(valor) -> int:
    return _escolha(valor, ALCANCES, "Alcance")


def duracao(valor) -> int:
    return _escolha(valor, DURACOES, "Duração")


def grau_limitado(valor) -> int:
    texto = _norm(valor)
    if texto in GRAUS_LIMITADOS:
        return GRAUS_LIMITADOS[texto]
    raise EdicaoError(f"Grau limitado '{valor}' inválido. Opções: {', '.join(GRAUS_LIMITADOS)}")


def salvamento(valor: str) -> str:
    """Nome canônico da defesa (sem acento/caixa); outro texto fica como veio."""
    for s in SALVAMENTOS:
        if _norm(s) == _norm(valor):
            return s
    return str(valor)


def pacote(valor: str) -> str:
    texto = _norm(valor)
    if texto.upper() in PACOTES.values():
        return texto.upper()
    for nome, pid in PACOTES.items():
        if nome.startswith(texto) and texto:
            return pid
    raise EdicaoError(f"Tipo de pacote '{valor}' inválido. Opções: {', '.join(PACOTES)}")


def removivel(valor) -> int:
    texto = _norm(valor)
    if texto in REMOVIVEL:
        return REMOVIVEL[texto]
    raise EdicaoError("Removível: nao (0), removivel (1) ou facilmente (2)")


def condicao(valor: str) -> dict:
    """'1:Tonto' → {"grau": 1, "valor": "Tonto"}."""
    grau, sep, texto = str(valor).partition(":")
    if not sep or not grau.strip().isdigit():
        raise EdicaoError(f"Condição '{valor}': use GRAU:TEXTO (ex.: 1:Tonto)")
    return {"t": "condicao", "grau": int(grau), "valor": texto.strip()}


def _inteiro(txt: str, rotulo: str) -> int:
    try:
        return int(txt)
    except ValueError as e:
        raise EdicaoError(f"{rotulo} '{txt}' deve ser um número inteiro") from e


# ── catálogo ──────────────────────────────────────────────────────
def efeito_do_poder(projeto: Path, poder: dict) -> dict:
    for e in cat.carregar(projeto, "efeitos"):
        if e["e_id"] == poder.get("e_id"):
            return e
    raise EdicaoError(f"Efeito '{poder.get('e_id')}' do poder não está no catálogo")


def modificador_id(projeto: Path, e_id: str | None, ref: str) -> str:
    """Id do modificador por id ou nome (os próprios do efeito primeiro)."""
    lista = [{**m, "m_id": m.get("m_id") or m.get("e_id")}
             for m in cat.modificadores(projeto, efeito=e_id)]
    try:
        return _acha(lista, "m_id", ref, "Modificador")["m_id"]
    except EdicaoError as e:
        if "ambígua" in str(e):
            raise
        raise EdicaoError(f"Modificador '{ref}' não existe no catálogo") from None


def modificador_do_poder(poder: dict, ref: str) -> str:
    lista = [{**m, "m_id": m.get("m_id") or m.get("e_id")}
             for m in poder.get("modificadores") or []]
    if not lista:
        raise EdicaoError(f"{poder.get('nome')} não tem modificadores")
    return _acha(lista, "m_id", ref, "Modificador")["m_id"]


def opcao_id(projeto: Path, e_id: str, ref: str) -> str:
    lista = [{"id": o["id"], "nome": o["desc"]} for o in cat.opcoes(projeto, e_id)]
    if not lista:
        raise EdicaoError("Este efeito não tem opções")
    try:
        return _acha(lista, "id", ref, "Opção")["id"]
    except EdicaoError as e:
        if "ambígua" in str(e):
            raise
        raise EdicaoError(f"Opção '{ref}' não existe em {e_id}") from None


def alvos(projeto: Path, efeito: dict) -> list[dict]:
    """Alvos possíveis de um efeito de bônus (Habilidade/Defesa/Vantagem/Perícia Aumentada)."""
    grupo = efeito.get("grupoOpt")
    if not grupo:
        if efeito.get("bonusTamanho"):
            raise EdicaoError(f"Os bônus de {efeito['efeito']} vêm da graduação; "
                              "use `poder graduacao`")
        raise EdicaoError(f"{efeito['efeito']} não tem alvos")
    return cat.carregar(projeto, grupo)


def alvo_id(projeto: Path, efeito: dict, ref: str) -> str:
    return _acha(alvos(projeto, efeito), "id", ref, "Alvo")["id"]


# ── argumentos compostos ──────────────────────────────────────────
def mods_adicionar(projeto: Path, e_id: str | None, valores) -> list[dict]:
    """-m ID[:GRAD[:TEXTO]] → ações mod_add."""
    acoes = []
    for v in valores:
        ref, _, resto = str(v).partition(":")
        grad, _, texto = resto.partition(":")
        acoes.append({"t": "mod_add", "id": modificador_id(projeto, e_id, ref.strip()),
                      "grad": _inteiro(grad, "Graduação do modificador") if grad else 1,
                      **({"texto": texto} if texto else {})})
    return acoes


def opcoes_adicionar(projeto: Path, e_id: str, valores) -> list[dict]:
    """-o ID[:TEXTO] → ações opt_add."""
    acoes = []
    for v in valores:
        ref, _, texto = str(v).partition(":")
        acoes.append({"t": "opt_add", "id": opcao_id(projeto, e_id, ref.strip()),
                      **({"texto": texto} if texto else {})})
    return acoes


def alvos_adicionar(projeto: Path, efeito: dict, valores) -> list[dict]:
    """-a ALVO[:VALOR] → ações alvo_add."""
    acoes = []
    for v in valores:
        ref, _, valor = str(v).partition(":")
        acoes.append({"t": "alvo_add", "id": alvo_id(projeto, efeito, ref.strip()),
                      "valor": _inteiro(valor, "Valor do alvo") if valor else 1})
    return acoes


def acoes_edicao(*, ataque=None, duracao_=None, acao_=None, alcance_=None, reacao=None,
                 grau_limitado_=None, condicoes=(), acerto=None, forca=None,
                 resistido=None, superado=None) -> list[dict]:
    """Ações de `poder editar` na ordem em que o motor deve aplicá-las:
    ataque redefine ação/alcance; duração pode mudar a ação; o grau limitado
    apaga condições, então vem antes delas."""
    acoes: list[dict] = []
    if ataque is not None:
        acoes.append({"t": "ataque", "valor": bool(ataque)})
    if duracao_ is not None:
        acoes.append({"t": "duracao", "valor": duracao(duracao_)})
    if acao_ is not None:
        acoes.append({"t": "acao", "valor": acao(acao_)})
    if alcance_ is not None:
        acoes.append({"t": "alcance", "valor": alcance(alcance_)})
    if reacao is not None:
        acoes.append({"t": "reacao", "valor": str(reacao)})
    if grau_limitado_ is not None:
        acoes.append({"t": "grau_limitado", "valor": grau_limitado(grau_limitado_)})
    acoes.extend(condicao(c) for c in condicoes)
    if acerto is not None:
        acoes.append({"t": "acerto", "valor": int(acerto)})
    if forca is not None:
        acoes.append({"t": "forca", "valor": bool(forca)})
    if resistido is not None:
        acoes.append({"t": "resistido", "valor": salvamento(resistido)})
    if superado is not None:
        acoes.append({"t": "superado", "valor": salvamento(superado)})
    return acoes


def resumo(poder: dict, indice: str | None = None) -> dict:
    """Resumo legível de um poder ou pacote para a saída da CLI."""
    base = {"indice": indice, "nome": poder.get("nome", ""), "efeito": poder.get("efeito", ""),
            "custo": poder.get("custo"), "idCriacao": poder.get("idCriacao")}
    if poder.get("class") == "PacotesEfeitos":
        return {**base, "tipo": poder.get("tipo"), "removivel": poder.get("removivel", 0),
                "efeitos": len(poder.get("efeitos") or [])}
    saida = {**base, "graduacao": poder.get("graduacao"),
             "acao": cat.ACAO.get(poder.get("acao"), poder.get("acao")),
             "alcance": cat.ALCANCE.get(poder.get("alcance"), poder.get("alcance")),
             "duracao": cat.DURACAO.get(poder.get("duracao"), poder.get("duracao"))}
    extras = {
        "reacao": poder.get("descReacao") or None,
        "ataque": poder.get("defAtaque") or None,
        "acerto": poder.get("acerto") or None,
        "baseado_em_forca": poder.get("baseadoForca") or None,
        "resistido": [r for r in poder.get("resistido") or [] if r] or None,
        "condicoes": poder.get("condicoes") if any(poder.get("condicoes") or []) else None,
        "modificadores": [f"{m.get('m_id')} {m.get('nome')}({m.get('grad', 1)})"
                          + (f" “{m['text_desc']}”" if m.get("text_desc") else "")
                          for m in poder.get("modificadores") or []] or None,
        "opcoes": [f"{o.get('ID')} {o.get('desc')}"
                   + (f" “{o['text_desc']}”" if o.get("text_desc") else "")
                   for o in poder.get("opt") or [] if "ID" in o] or None,
        "alvos": [f"{a.get('id')} {a.get('nome')} +{a.get('valor')}"
                  for a in poder.get("alvoAumento") or []] or None,
    }
    return {**saida, **{k: v for k, v in extras.items() if v is not None}}
