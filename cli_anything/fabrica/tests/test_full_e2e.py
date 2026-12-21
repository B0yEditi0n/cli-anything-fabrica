"""Testes E2E: rodam o motor real do app (Flutter) e o comando instalado.

Exigem o Flutter SDK e o projeto fabrica_do_multiverso. Sem eles os testes
FALHAM (não são pulados), como pede a metodologia CLI-Anything.
"""

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from cli_anything.fabrica.core import edicao, project
from cli_anything.fabrica.utils import fabrica_backend as motor

PROJETO = motor.localizar_projeto()
FIXTURES = PROJETO / "test" / "fixtures"


def _resolve_cli(name):
    import shutil
    force = os.environ.get("CLI_ANYTHING_FORCE_INSTALLED", "").strip() == "1"
    path = shutil.which(name)
    if path:
        print(f"[_resolve_cli] Using installed command: {path}")
        return [path]
    if force:
        raise RuntimeError(f"{name} not found in PATH. Install with: pip install -e .")
    module = name.replace("cli-anything-", "cli_anything.") + "." + name.split("-")[-1] + "_cli"
    print(f"[_resolve_cli] Falling back to: {sys.executable} -m {module}")
    return [sys.executable, "-m", module]


CLI = _resolve_cli("cli-anything-fabrica")
ENV = {**os.environ, "FABRICA_PROJETO": str(PROJETO)}


def rodar(*args, ok=True):
    p = subprocess.run([*CLI, "--json", *args], capture_output=True, text=True, env=ENV, timeout=900)
    if ok:
        assert p.returncode == 0, p.stdout + p.stderr
    return p


def dados(*args):
    return json.loads(rodar(*args).stdout)


# ── motor direto ──────────────────────────────────────────────────
class TestMotor:
    def test_nova_ficha_tem_formato_do_app(self):
        f = motor.executar("nova", nome="Motor", np=8)["ficha"]
        project.validar_estrutura(f)
        assert f["pesonagem"] == {"nome": "Motor", "np": 8}
        assert len(f["habilidades"]) == 8 and len(f["defesas"]) == 5
        assert len(f["pericias"]) >= 13

    def test_analise_em_branco(self):
        f = motor.executar("nova", np=10)["ficha"]
        a = motor.executar("analisar", ficha=f)["analise"]
        assert a["pontos"]["total"] == 0
        assert a["pontos"]["disponivel"] == 150
        assert a["erros"] == []

    def test_operacao_invalida_falha(self):
        with pytest.raises(motor.BackendError, match="desconhecida"):
            motor.executar("xyz")


# ── CLI instalada, fluxos reais ───────────────────────────────────
class TestFluxos:
    def test_heroi_completo(self, tmp_path):
        """Cria um herói, distribui pontos, adiciona poder e vantagem,
        valida, regradua o poder e exporta PDF."""
        arq = str(tmp_path / "heroi.zip")
        rodar("-f", arq, "ficha", "nova", "-n", "Aurora", "--np", "10")
        rodar("-f", arq, "habilidade", "definir", "FOR", "4")
        rodar("-f", arq, "habilidade", "definir", "Luta", "6")
        rodar("-f", arq, "defesa", "definir", "Esquiva", "6")
        rodar("-f", arq, "pericia", "definir", "Percepção", "8")
        p = dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Rajada Solar", "-g", "10", "-m", "E049")
        assert p["custo"] == 20
        v = dados("-f", arq, "vantagem", "adicionar", "V013", "-g", "2")
        assert v["graduacao"] == 2

        a = dados("-f", arq, "ficha", "analisar")
        assert a["pontos"]["habilidades"] == 20
        assert a["pontos"]["defesas"] == 6
        assert a["pontos"]["pericias"] == 4
        assert a["pontos"]["poderes"] == 20
        assert a["pontos"]["vantagens"] == 2
        esquiva = next(d for d in a["defesas"] if d["id"] == "D001")
        assert esquiva["total"] == 6  # AGI 0 + 6

        # Dano é Perto: Luta 6 + Ataque Corpo-a-Corpo 2 = +8; dano 10 → 18 ≤ 20
        assert not [e for e in a["erros"] if e["tipo"] == "E"]
        rodar("-f", arq, "vantagem", "graduar", "V013", "8")
        erros = dados("-f", arq, "ficha", "validar")["erros"]
        assert any("Rajada Solar" in e["msg"] for e in erros)
        assert rodar("-f", arq, "ficha", "validar", "--estrito", ok=False).returncode == 2

        r = dados("-f", arq, "poder", "graduacao", "Rajada Solar", "4")
        assert r["custo"] == 8

        pdf = tmp_path / "heroi.pdf"
        out = dados("-f", arq, "exportar", "pdf", str(pdf))
        assert pdf.read_bytes()[:5] == b"%PDF-" and out["bytes"] > 1000
        print(f"\n  PDF: {pdf} ({out['bytes']} bytes)")

        with zipfile.ZipFile(arq) as z:
            f = json.loads(z.read("ficha.json"))
        assert f["pesonagem"]["nome"] == "Aurora"
        assert f["poderes"][0]["graduacao"] == 4

    def test_validacao_pericia_acima_do_limite(self, tmp_path):
        arq = str(tmp_path / "p.json")
        rodar("ficha", "nova", "--np", "5", "-o", arq)
        rodar("-f", arq, "pericia", "definir", "P001", "20")
        erros = dados("-f", arq, "ficha", "validar")["erros"]
        assert [e["id"] for e in erros if e["tipo"] == "P"] == [["P001"]]

    def test_pontos_acima_do_orcamento(self, tmp_path):
        arq = str(tmp_path / "o.zip")
        rodar("ficha", "nova", "--np", "1", "-o", arq)
        for h in ("FOR", "VIG", "AGI", "DES"):
            rodar("-f", arq, "habilidade", "definir", h, "5")
        erros = dados("-f", arq, "ficha", "validar")["erros"]
        assert any(e["tipo"] == "T" for e in erros)

    def test_progressao_aumenta_np_e_pp(self, tmp_path):
        arq = str(tmp_path / "prog.zip")
        rodar("ficha", "nova", "--np", "10", "-o", arq)
        rodar("-f", arq, "progressao", "adicionar", "Sessão 1", "--pp", "6", "--np", "1")
        a = dados("-f", arq, "ficha", "analisar")
        assert a["npAtual"] == 11 and a["pontos"]["disponivel"] == 156
        rodar("-f", arq, "progressao", "ativar", "0", "--nao")
        assert dados("-f", arq, "ficha", "analisar")["npAtual"] == 10

    def test_importar_poder_supremo(self, tmp_path):
        arq = tmp_path / "sentinela.zip"
        r = dados("importar", "poder-supremo", str(FIXTURES / "poder_supremo_sentinela.json"), "-o", str(arq))
        assert r["importada"] and r["poderes"] > 0
        a = dados("-f", str(arq), "ficha", "analisar")
        assert a["pontos"]["total"] > 0
        f, _ = project.carregar(arq)
        project.validar_estrutura(f)

    def test_normalizar_preserva(self, tmp_path):
        arq = tmp_path / "n.json"
        rodar("ficha", "nova", "-n", "N", "-o", str(arq))
        rodar("-f", str(arq), "habilidade", "definir", "LUT", "7")
        antes = json.loads(arq.read_text())
        rodar("-f", str(arq), "ficha", "normalizar")
        depois = json.loads(arq.read_text())
        assert depois["habilidades"] == antes["habilidades"]
        assert depois["pesonagem"] == antes["pesonagem"]

    def test_remover_e_listar(self, tmp_path):
        arq = str(tmp_path / "r.zip")
        rodar("ficha", "nova", "-o", arq)
        rodar("-f", arq, "poder", "adicionar", "E013", "-n", "A", "-g", "2")
        rodar("-f", arq, "poder", "adicionar", "E013", "-n", "B", "-g", "3")
        rodar("-f", arq, "poder", "remover", "A")
        ps = dados("-f", arq, "poder", "listar")
        assert [p["nome"] for p in ps] == ["B"]
        rodar("-f", arq, "complicacao", "adicionar", "Motivação", "Proteger a cidade")
        assert dados("-f", arq, "complicacao", "listar")[0]["titulo"] == "Motivação"

    def test_erros_claros(self, tmp_path):
        arq = str(tmp_path / "e.zip")
        rodar("ficha", "nova", "-o", arq)
        p = rodar("-f", arq, "habilidade", "definir", "XYZ", "1", ok=False)
        assert p.returncode == 1 and "não encontrada" in json.loads(p.stdout)["erro"]
        p = rodar("-f", arq, "poder", "adicionar", "efeito-que-nao-existe", ok=False)
        assert p.returncode == 1

    def test_repl_desfazer(self, tmp_path):
        arq = tmp_path / "repl.zip"
        rodar("ficha", "nova", "-o", str(arq))
        script = (f"ficha abrir {arq}\nhabilidade definir FOR 9\npersonagem np 12\n"
                  "desfazer\nficha salvar\nsair\n")
        p = subprocess.run(CLI, input=script, capture_output=True, text=True, env=ENV, timeout=120)
        assert p.returncode == 0, p.stderr
        f, _ = project.carregar(arq)
        assert f["pesonagem"]["np"] == 10
        assert next(h for h in f["habilidades"] if h["id"] == "FOR")["valor"] == 9

    def test_catalogo_real(self):
        es = dados("catalogo", "efeitos")
        assert len(es) == len(json.loads((PROJETO / "assets/poderes/efeitos.json").read_text()))
        assert dados("catalogo", "vantagens", "ataque poderoso")[0]["id"] == "V021"

    def test_efeito_com_opcoes(self, tmp_path):
        """Imunidade: a graduação é a soma das opções; Transformar: as opções
        definem o custo-base."""
        arq = str(tmp_path / "opt.zip")
        rodar("ficha", "nova", "-o", arq)
        imun = dados("-f", arq, "poder", "adicionar", "Imunidade", "-o", "OP01", "-o", "OP02")
        assert (imun["graduacao"], imun["custo"]) == (3, 3)
        tr = dados("-f", arq, "poder", "adicionar", "Transformar", "-g", "3", "-o", "OP01:Pedra em ouro")
        assert tr["custo"] == 6
        p = rodar("-f", arq, "poder", "adicionar", "Imunidade", "-o", "NAOEXISTE", ok=False)
        assert "não existe" in json.loads(p.stdout)["erro"]


# ── poderes: pacotes, alvos, ataque, modificadores, duplicar ─────
def _poder(ficha, nome):
    for idx, p in edicao.iterar_poderes(ficha["poderes"]):
        if p.get("nome") == nome:
            return p
    raise AssertionError(f"poder {nome} ausente")


class TestPoderesMotor:
    """Regras de poderes direto no motor (um processo só, via `lote`)."""

    def test_lote_pacotes_bonus_e_duplicacao(self):
        r = motor.executar("lote", ops=[
            {"op": "nova", "nome": "Lote", "np": 10},
            {"op": "pacote-novo", "pacote": "P003", "nome": "Arsenal"},                    # 1
            {"op": "poder-novo", "efeito": "E013", "nome": "Laser", "graduacao": 10,
             "dentro": "$1"},                                                              # 2
            {"op": "poder-novo", "efeito": "PB02", "nome": "Escudo", "dentro": "$1",
             "acoes": [{"t": "alvo_add", "id": "D001", "valor": 5}]},                      # 3
            {"op": "poder-graduacao", "idCriacao": "$2", "graduacao": 12},                  # 4
            {"op": "poder-novo", "efeito": "E030", "graduacao": 6},                         # 5
            {"op": "poder-editar", "idCriacao": "$5",
             "acoes": [{"t": "graduacao", "valor": 8}]},                                    # 6
            {"op": "poder-novo", "efeito": "PB04", "nome": "Treino",
             "acoes": [{"t": "alvo_add", "id": "P001", "valor": 5}]},                      # 7
            {"op": "poder-novo", "efeito": "PB03", "nome": "Sorte",
             "acoes": [{"t": "alvo_add", "id": "V001", "valor": 1}]},                      # 8
            {"op": "poder-duplicar", "idCriacao": "$1", "nome": "Arsenal 2"},               # 9
            {"op": "analisar"},                                                             # 10
        ])
        f, res = r["ficha"], r["resultados"]
        arsenal, copia = _poder(f, "Arsenal"), _poder(f, "Arsenal 2")
        # Alternativos: o mais caro (Laser 12) + 1 por alternativo
        assert arsenal["custo"] == 13 and copia["custo"] == 13
        escudo = arsenal["efeitos"][1]
        assert escudo["idArranjo"] == arsenal["idCriacao"]
        # Cópia: ids novos em tudo, bônus ligado ao arranjo novo
        ids = {p["idCriacao"] for _, p in edicao.iterar_poderes([arsenal])}
        ids_copia = {p["idCriacao"] for _, p in edicao.iterar_poderes([copia])}
        assert not ids & ids_copia
        assert copia["efeitos"][1]["idArranjo"] == copia["idCriacao"]
        # Perícia Aumentada: 1 PP a cada 2 graduações
        assert _poder(f, "Treino")["custo"] == 3
        assert any(v["id"] == "V001" and v.get("addByPower") for v in f["vantagens"])

        a = res[10]["analise"]
        total = {d["id"]: d["total"] for d in a["defesas"]}
        assert total["D004"] == 8                     # Proteção 8
        assert total["D001"] == 10                    # um Escudo em cada arranjo: os dois valem
        assert next(p for p in a["pericias"] if p["id"] == "P001")["total"] == 5
        assert a["pontos"]["poderes"] == 13 + 13 + 8 + 3 + 1

    def test_arquivo_reabre_igual_no_app(self):
        """O arquivo gerado é lido pelo app (reInit) e devolvido sem mudanças."""
        r = motor.executar("lote", ops=[
            {"op": "nova", "nome": "Ida e volta", "np": 10},
            {"op": "pacote-novo", "pacote": "P001", "nome": "Cinto", "removivel": 1},
            {"op": "poder-novo", "efeito": "E013", "graduacao": 10, "dentro": "$1",
             "acoes": [{"t": "alcance", "valor": 2}, {"t": "acerto", "valor": 2},
                       {"t": "mod_add", "id": "E049", "grad": 1, "texto": "cone"}]},
            {"op": "poder-novo", "efeito": "E001", "nome": "Sono", "graduacao": 6,
             "acoes": [{"t": "grau_limitado", "valor": 1},
                       {"t": "condicao", "grau": 1, "valor": "Tonto"},
                       {"t": "resistido", "valor": "Vontade"}]},
            {"op": "poder-novo", "efeito": "PB01", "acoes": [{"t": "alvo_add", "id": "FOR", "valor": 3}]},
        ])
        f = r["ficha"]
        volta = motor.executar("normalizar", ficha=f)["ficha"]
        assert volta["poderes"] == f["poderes"]
        assert volta["habilidades"] == f["habilidades"]
        cinto = f["poderes"][0]
        assert cinto["removivel"] == 1 and cinto["custo"] == 31 - 6  # 31 - 1 a cada 5


class TestPoderesCli:
    def test_item1_pacotes(self, tmp_path):
        """Pacotes: arranjo, ligados aninhados, recusa de aninhamento, removível."""
        arq = str(tmp_path / "pac.zip")
        rodar("ficha", "nova", "-o", arq)
        pac = dados("-f", arq, "poder", "pacote", "novo", "alternativo", "-n", "Arsenal")
        assert (pac["indice"], pac["tipo"]) == ("0", "E")
        laser = dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Laser", "-g", "10",
                      "--dentro", "Arsenal")
        assert laser["indice"] == "0.0"
        lig = dados("-f", arq, "poder", "pacote", "novo", "ligado", "-n", "Combo", "--dentro", "0")
        assert lig["indice"] == "0.1"
        p = rodar("-f", arq, "poder", "pacote", "novo", "alternativo", "--dentro", "Arsenal", ok=False)
        assert p.returncode == 1 and "Efeitos Ligados" in json.loads(p.stdout)["erro"]
        p = rodar("-f", arq, "poder", "adicionar", "Dano", "--dentro", "Laser", ok=False)
        assert "não é um pacote" in json.loads(p.stdout)["erro"]
        cinto = dados("-f", arq, "poder", "pacote", "novo", "pacote", "-n", "Cinto",
                      "--removivel", "removivel")
        assert cinto["removivel"] == 1
        dados("-f", arq, "poder", "adicionar", "Dano", "-g", "10", "--dentro", "Cinto")
        custos = {p["nome"]: p["custo"] for p in dados("-f", arq, "poder", "listar")}
        assert custos["Arsenal"] == 11      # 10 + 1 (Ligado vazio custa 0)
        assert custos["Cinto"] == 8         # 10 - 1 a cada 5
        assert dados("-f", arq, "ficha", "analisar")["pontos"]["poderes"] == 19

    def test_item2_graduacao_dentro_de_pacote(self, tmp_path):
        arq = str(tmp_path / "grad.zip")
        rodar("ficha", "nova", "-o", arq)
        dados("-f", arq, "poder", "pacote", "novo", "alternativo", "-n", "Arsenal")
        dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Laser", "-g", "10", "--dentro", "Arsenal")
        dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Gelo", "-g", "6", "--dentro", "Arsenal")
        laser = dados("-f", arq, "poder", "graduacao", "0.0", "12")
        assert (laser["indice"], laser["graduacao"], laser["custo"]) == ("0.0", 12, 12)
        assert dados("-f", arq, "poder", "listar")[0]["custo"] == 13   # 12 + 1 alternativo
        p = rodar("-f", arq, "poder", "graduacao", "Arsenal", "3", ok=False)
        assert "Pacotes não têm graduação" in json.loads(p.stdout)["erro"]

    def test_item3_alvos_de_bonus(self, tmp_path):
        """Habilidade/Perícia Aumentada e Proteção aplicam os bônus na ficha."""
        arq = str(tmp_path / "bonus.zip")
        rodar("ficha", "nova", "-o", arq)
        forte = dados("-f", arq, "poder", "adicionar", "Habilidade Aumentada", "-n", "Forte",
                      "-a", "FOR:4", "-a", "agilidade:2")
        assert (forte["graduacao"], forte["custo"]) == (6, 12)
        forte = dados("-f", arq, "poder", "alvo", "rm", "Forte", "AGI")
        assert (forte["graduacao"], forte["custo"]) == (4, 8)
        dados("-f", arq, "poder", "adicionar", "Proteção", "-g", "3")
        assert dados("-f", arq, "poder", "graduacao", "Proteção", "5")["alvos"] == ["D004 Proteção +5"]
        treino = dados("-f", arq, "poder", "adicionar", "Perícia Aumentada", "-a", "Acrobacias:4")
        assert treino["custo"] == 2
        p = rodar("-f", arq, "poder", "alvo", "add", "Proteção", "D004", "2", ok=False)
        assert "graduação" in json.loads(p.stdout)["erro"]
        a = dados("-f", arq, "ficha", "analisar")
        hab = {h["id"]: h["total"] for h in a["habilidades"]}
        assert (hab["FOR"], hab["AGI"]) == (4, 0)
        assert next(d for d in a["defesas"] if d["id"] == "D004")["total"] == 5
        assert next(p for p in a["pericias"] if p["id"] == "P001")["total"] == 4
        assert a["pontos"]["poderes"] == 8 + 5 + 2

    def test_item4_parametros_de_ataque(self, tmp_path):
        """Acerto, Baseado em Força, salvamento, condições da Aflição e efeito pessoal como ataque."""
        arq = str(tmp_path / "atk.zip")
        rodar("ficha", "nova", "-o", arq)
        rodar("-f", arq, "habilidade", "definir", "FOR", "4")
        dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Soco", "-g", "8")
        soco = dados("-f", arq, "poder", "editar", "Soco", "--acerto", "2",
                     "--resistido", "fortitude", "--forca")
        # 1 × 8 + 1 (acerto) − 4 (Força) + 8 (Fortitude)
        assert soco["custo"] == 13 and soco["resistido"] == ["Fortitude"]
        assert soco["acerto"] == 2 and soco["baseado_em_forca"] is True
        p = rodar("-f", arq, "poder", "editar", "Soco", "--resistido", "Esquiva", ok=False)
        assert "Resistência, Vontade, Fortitude" in json.loads(p.stdout)["erro"]

        dados("-f", arq, "poder", "adicionar", "Aflição", "-n", "Sono", "-g", "6")
        sono = dados("-f", arq, "poder", "editar", "Sono", "--grau-limitado", "sem-terceiro",
                     "--condicao", "1:Tonto", "--condicao", "2:Atordoado",
                     "--resistido", "vontade", "--superado", "fortitude")
        assert sono["custo"] == 3
        assert sono["condicoes"] == ["Tonto", "Atordoado", ""]
        assert sono["resistido"] == ["Vontade", "Fortitude"]
        p = rodar("-f", arq, "poder", "editar", "Sono", "--condicao", "3:Paralisado", ok=False)
        assert "3º grau" in json.loads(p.stdout)["erro"]
        p = rodar("-f", arq, "poder", "editar", "Sono", "--forca", ok=False)
        assert "Baseado em Força" in json.loads(p.stdout)["erro"]

        dados("-f", arq, "poder", "adicionar", "Imunidade", "-n", "Toque", "-o", "OP01")
        toque = dados("-f", arq, "poder", "editar", "Toque", "--ataque")
        assert (toque["ataque"], toque["acao"], toque["alcance"]) == (True, "Padrão", "Perto")
        p = rodar("-f", arq, "poder", "editar", "Soco", "--ataque", ok=False)
        assert "alcance pessoal" in json.loads(p.stdout)["erro"]

    def test_item5_acao_alcance_duracao(self, tmp_path):
        arq = str(tmp_path / "aad.zip")
        rodar("ficha", "nova", "-o", arq)
        dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Raio", "-g", "8")
        raio = dados("-f", arq, "poder", "editar", "Raio", "--alcance", "distancia",
                     "--acao", "reacao", "--reacao", "quando atacado")
        # (1 + 1 alcance + 3 reação) × 8
        assert (raio["alcance"], raio["acao"], raio["reacao"], raio["custo"]) == (
            "À Distância", "Reação", "quando atacado", 40)
        p = rodar("-f", arq, "poder", "editar", "Raio", "--duracao", "sustentado", ok=False)
        assert "não pode ficar Sustentado" in json.loads(p.stdout)["erro"]
        p = rodar("-f", arq, "poder", "editar", "Raio", "--alcance", "pessoal", ok=False)
        assert "não pode ter alcance Pessoal" in json.loads(p.stdout)["erro"]
        dados("-f", arq, "poder", "adicionar", "Proteção", "-g", "4")
        prot = dados("-f", arq, "poder", "editar", "Proteção", "--duracao", "sustentado")
        # Permanente → Sustentado: a ação passa a Livre e o custo não muda
        assert (prot["duracao"], prot["acao"], prot["custo"]) == ("Sustentado", "Livre", 4)

    def test_item6_modificadores_e_opcoes(self, tmp_path):
        """Editar extras, falhas e opções depois de criar o efeito."""
        arq = str(tmp_path / "mod.zip")
        rodar("ficha", "nova", "-o", arq)
        raio = dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Raio", "-g", "10", "-m", "Área:1:cone")
        assert raio["custo"] == 20 and raio["modificadores"] == ["E049 Área(1) “cone”"]
        assert dados("-f", arq, "poder", "modificador", "grad", "Raio", "area", "2")["custo"] == 30
        assert dados("-f", arq, "poder", "modificador", "add", "Raio", "Penetrante", "-g", "3")["custo"] == 33
        raio = dados("-f", arq, "poder", "modificador", "texto", "Raio", "Área", "linha")
        assert "E049 Área(2) “linha”" in raio["modificadores"]
        raio = dados("-f", arq, "poder", "modificador", "rm", "Raio", "Área")
        assert raio["custo"] == 13 and raio["modificadores"] == ["E023 Penetrante(3)"]
        p = rodar("-f", arq, "poder", "modificador", "grad", "Raio", "Penetrante", "11", ok=False)
        assert "aceita de 1 a 10" in json.loads(p.stdout)["erro"]
        p = rodar("-f", arq, "poder", "modificador", "add", "Raio", "Penetrante", ok=False)
        assert "já tem" in json.loads(p.stdout)["erro"]

        dados("-f", arq, "poder", "adicionar", "Imunidade", "-n", "Imune", "-o", "Doença")
        assert dados("-f", arq, "poder", "opcao", "add", "Imune", "Envelhecimento")["graduacao"] == 3
        imune = dados("-f", arq, "poder", "opcao", "rm", "Imune", "Doença")
        assert (imune["graduacao"], imune["opcoes"]) == (1, ["OP01 Envelhecimento"])

    def test_item7_duplicar(self, tmp_path):
        arq = str(tmp_path / "dup.zip")
        rodar("ficha", "nova", "-o", arq)
        dados("-f", arq, "poder", "adicionar", "Dano", "-n", "Raio", "-g", "10")
        dados("-f", arq, "poder", "pacote", "novo", "alternativo", "-n", "Arsenal")
        copia = dados("-f", arq, "poder", "duplicar", "Raio", "--dentro", "Arsenal", "-n", "Raio Frio")
        assert (copia["indice"], copia["custo"]) == ("1.0", 10)
        dados("-f", arq, "poder", "adicionar", "Defesa Aumentada", "-n", "Escudo",
              "-a", "Esquiva:3", "--dentro", "Arsenal")
        solto = dados("-f", arq, "poder", "duplicar", "Escudo", "--raiz", "-n", "Escudo Fixo")
        assert solto["indice"] == "2"
        dup = dados("-f", arq, "poder", "duplicar", "Arsenal")
        assert dup["indice"] == "3" and dup["custo"] == 11
        f, _ = project.carregar(arq)
        ids = [p["idCriacao"] for _, p in edicao.iterar_poderes(f["poderes"])]
        assert len(ids) == len(set(ids))
        esquiva = next(d for d in f["defesas"] if d["id"] == "D001")
        arranjos = sorted(b["idArranjo"] for b in esquiva["bonus"])
        assert arranjos == sorted(["", _poder(f, "Arsenal")["idCriacao"], f["poderes"][3]["idCriacao"]])
