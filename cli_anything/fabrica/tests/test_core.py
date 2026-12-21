"""Testes unitários: dados sintéticos, sem Flutter."""

import copy
import json
import zipfile

import pytest

from cli_anything.fabrica.core import catalogo, edicao, project
from cli_anything.fabrica.core import poderes
from cli_anything.fabrica.core.session import Sessao, SessaoError
from cli_anything.fabrica.utils import fabrica_backend


def ficha_base():
    return {
        "pesonagem": {"nome": "Teste", "np": 10},
        "habilidades": [{"id": i, "nome": n, "valor": 0, "bonus": [], "ausente": False}
                        for i, n in edicao.HABILIDADES.items()],
        "defesas": [{"id": i, "nome": n, "valor": 0, "bonus": [], "idHabi": "AGI",
                     "idOpDefesa": "", "imune": False} for i, n in edicao.DEFESAS.items()],
        "poderes": [],
        "pericias": [{"id": "P001", "nome": "Acrobacias", "valor": 0, "idHab": "AGI",
                      "treinado": True, "bonus": [], "classe": "Pericia"},
                     {"id": "P008", "nome": "Percepção", "valor": 0, "idHab": "PRO",
                      "treinado": False, "bonus": [], "classe": "Pericia"}],
        "vantagens": [],
        "complicacoes": [],
        "progressao": [],
        "ofensiva": {"desarmado": True, "arremesso": True},
    }


# ── project ───────────────────────────────────────────────────────
class TestProject:
    def test_zip_roundtrip(self, tmp_path):
        f = ficha_base()
        p = project.salvar(tmp_path / "h.zip", f, b"\xff\xd8img")
        with zipfile.ZipFile(p) as z:
            assert set(z.namelist()) == {"ficha.json", "imagem.jpg"}
        f2, img = project.carregar(p)
        assert f2 == f and img == b"\xff\xd8img"

    def test_json_roundtrip(self, tmp_path):
        f = ficha_base()
        p = project.salvar(tmp_path / "h.json", f)
        assert json.loads(p.read_text()) == f
        assert project.carregar(p) == (f, b"")

    def test_sem_extensao_vira_zip(self, tmp_path):
        assert project.salvar(tmp_path / "heroi", ficha_base()).suffix == ".zip"

    def test_aspas_no_nome(self, tmp_path):
        f = ficha_base()
        f["pesonagem"]["nome"] = 'Capitão "X"'
        p = project.salvar(tmp_path / "h.zip", f)
        assert project.carregar(p)[0]["pesonagem"]["nome"] == 'Capitão "X"'

    def test_estrutura_invalida(self, tmp_path):
        (tmp_path / "x.json").write_text('{"a": 1}')
        with pytest.raises(project.FichaError, match="sem as chaves"):
            project.carregar(tmp_path / "x.json")

    def test_portfolio_poder_supremo_recusado(self, tmp_path):
        (tmp_path / "ps.json").write_text('{"characters": []}')
        with pytest.raises(project.FichaError, match="Poder Supremo"):
            project.carregar(tmp_path / "ps.json")

    def test_arquivo_inexistente(self, tmp_path):
        with pytest.raises(project.FichaError):
            project.carregar(tmp_path / "nada.zip")

    def test_resumo_conta_pacotes(self):
        f = ficha_base()
        f["poderes"] = [{"class": "EfeitoDano"},
                        {"class": "PacotesEfeitos", "efeitos": [{"class": "Efeito"}, {"class": "Efeito"}]}]
        f["progressao"] = [{"pp": 3, "np": 1, "ativo": True}, {"pp": 5, "np": 1, "ativo": False}]
        r = project.resumo(f)
        assert r["poderes"] == 2 and r["efeitos"] == 3
        assert r["pp_progressao"] == 3 and r["np_progressao"] == 1


# ── edicao ────────────────────────────────────────────────────────
class TestEdicao:
    def test_habilidade_por_id_nome_e_prefixo(self):
        f = ficha_base()
        edicao.definir_habilidade(f, "FOR", 4)
        edicao.definir_habilidade(f, "agilidade", 2)
        edicao.definir_habilidade(f, "Pront", 3)
        vals = {h["id"]: h["valor"] for h in f["habilidades"]}
        assert (vals["FOR"], vals["AGI"], vals["PRO"]) == (4, 2, 3)

    def test_habilidade_ambigua(self):
        with pytest.raises(edicao.EdicaoError, match="ambígua"):
            edicao.definir_habilidade(ficha_base(), "P", 1)  # Prontidão / Presença

    def test_habilidade_valor_invalido(self):
        with pytest.raises(edicao.EdicaoError):
            edicao.definir_habilidade(ficha_base(), "FOR", "x")

    def test_ausente_zera(self):
        f = ficha_base()
        edicao.definir_habilidade(f, "INT", 3)
        edicao.definir_ausente(f, "INT")
        h = next(h for h in f["habilidades"] if h["id"] == "INT")
        assert h["ausente"] and h["valor"] == 0

    def test_resistencia_nao_comprada(self):
        with pytest.raises(edicao.EdicaoError, match="Resistência"):
            edicao.definir_defesa(ficha_base(), "Resistência", 3)

    def test_pericia_sem_acento(self):
        f = ficha_base()
        edicao.definir_pericia(f, "percepcao", 6)
        assert f["pericias"][1]["valor"] == 6

    def test_np(self):
        f = ficha_base()
        edicao.definir_np(f, 12)
        assert f["pesonagem"]["np"] == 12
        with pytest.raises(edicao.EdicaoError):
            edicao.definir_np(f, -1)

    def test_vantagens(self):
        f = ficha_base()
        f["vantagens"] = [{"id": "V011", "nome": "ATAQUE À DISTÂNCIA", "graduado": True, "graduacao": 1},
                          {"id": "V021", "nome": "ATAQUE PODEROSO", "graduado": False}]
        edicao.graduar_vantagem(f, "V011", 4)
        assert f["vantagens"][0]["graduacao"] == 4
        with pytest.raises(edicao.EdicaoError, match="não é graduada"):
            edicao.graduar_vantagem(f, "V021", 2)
        edicao.remover_vantagem(f, "ataque poderoso")
        assert [v["id"] for v in f["vantagens"]] == ["V011"]

    def test_vantagem_de_poder_nao_removida(self):
        f = ficha_base()
        f["vantagens"] = [{"id": "V001", "nome": "X", "addByPower": True}]
        with pytest.raises(edicao.EdicaoError, match="poder"):
            edicao.remover_vantagem(f, "V001")

    def _poderes(self):
        f = ficha_base()
        f["poderes"] = [
            {"nome": "Rajada", "efeito": "Dano", "class": "EfeitoDano", "idCriacao": "P1",
             "graduacao": 10, "custo": 10, "modificadores": []},
            {"nome": "Kit", "class": "PacotesEfeitos", "idCriacao": "K1", "efeitos": [
                {"nome": "Força Extra", "class": "EfeitoBonus", "idCriacao": "P2", "graduacao": 2},
            ]},
        ]
        f["habilidades"][0]["bonus"] = [{"idOrigem": "P2", "valor": 2}, {"idOrigem": "OUTRO", "valor": 1}]
        f["vantagens"] = [{"id": "V9", "nome": "Dada", "addByPower": True, "idOrigem": "P2"}]
        return f

    def test_listar_poderes_indices(self):
        idx = [p["indice"] for p in edicao.listar_poderes(self._poderes())]
        assert idx == ["0", "1", "1.0"]

    def test_achar_poder(self):
        f = self._poderes()
        assert edicao.achar_poder(f, "1.0")[1]["idCriacao"] == "P2"
        assert edicao.achar_poder(f, "rajada")[1]["idCriacao"] == "P1"
        assert edicao.achar_poder(f, "P2")[1]["nome"] == "Força Extra"
        with pytest.raises(edicao.EdicaoError):
            edicao.achar_poder(f, "nada")

    def test_remover_pacote_limpa_bonus(self):
        f = self._poderes()
        edicao.remover_poder(f, "Kit")
        assert len(f["poderes"]) == 1
        assert f["habilidades"][0]["bonus"] == [{"idOrigem": "OUTRO", "valor": 1}]
        assert f["vantagens"] == []

    def test_renomear_descrever(self):
        f = self._poderes()
        edicao.renomear_poder(f, "0", "Raio")
        edicao.descrever_poder(f, "Raio", "luz")
        assert f["poderes"][0]["nome"] == "Raio" and f["poderes"][0]["descricao"] == "luz"

    def test_complicacoes(self):
        f = ficha_base()
        edicao.adicionar_complicacao(f, "Motivação", "Justiça")
        edicao.adicionar_complicacao(f, "Fraqueza", "Kryptonita")
        edicao.remover_complicacao(f, 0)
        assert f["complicacoes"] == [{"titulo": "Fraqueza", "desc": "Kryptonita"}]

    def test_progressao(self):
        f = ficha_base()
        r = edicao.adicionar_sessao(f, "Sessão 1", pp=5, np=1, data="2026-01-01")
        r2 = edicao.adicionar_sessao(f, "Sessão 2", pp=3)
        assert r["id"] != r2["id"]
        edicao.ativar_sessao(f, 0, False)
        assert f["progressao"][0]["ativo"] is False
        edicao.remover_sessao(f, str(r2["id"]))
        assert len(f["progressao"]) == 1
        with pytest.raises(edicao.EdicaoError):
            edicao.adicionar_sessao(f, "x", pp=101)

    def test_progressao_descricao_truncada(self):
        f = ficha_base()
        r = edicao.adicionar_sessao(f, "x", descricao="a" * 600)
        assert len(r["descricao"]) == 500

    def test_ofensiva(self):
        f = ficha_base()
        del f["ofensiva"]
        assert edicao.definir_ofensiva(f, desarmado=False) == {"desarmado": False, "arremesso": True}


# ── sessão ────────────────────────────────────────────────────────
class TestSessao:
    def test_sem_ficha(self):
        with pytest.raises(SessaoError):
            Sessao().aplicar("x", edicao.definir_np, 3)

    def test_undo_redo(self):
        s = Sessao()
        s.definir(ficha_base())
        s.aplicar("FOR 4", edicao.definir_habilidade, "FOR", 4)
        s.aplicar("NP 12", edicao.definir_np, 12)
        assert s.desfazer() == "NP 12"
        assert s.ficha["pesonagem"]["np"] == 10
        assert s.desfazer() == "FOR 4"
        assert s.ficha["habilidades"][0]["valor"] == 0
        assert s.refazer() == "FOR 4"
        assert s.ficha["habilidades"][0]["valor"] == 4
        assert s.historico() == {"desfazer": ["FOR 4"], "refazer": ["NP 12"]}

    def test_nova_edicao_limpa_refazer(self):
        s = Sessao()
        s.definir(ficha_base())
        s.aplicar("a", edicao.definir_np, 11)
        s.desfazer()
        s.aplicar("b", edicao.definir_np, 9)
        with pytest.raises(SessaoError):
            s.refazer()

    def test_undo_pesado(self):
        s = Sessao()
        s.definir(ficha_base())
        original = copy.deepcopy(s.ficha)
        for i in range(50):
            s.aplicar(f"FOR {i}", edicao.definir_habilidade, "FOR", i)
        for _ in range(50):
            s.desfazer()
        assert s.ficha == original
        with pytest.raises(SessaoError):
            s.desfazer()

    def test_resultado_com_ficha_substitui(self):
        s = Sessao()
        s.definir(ficha_base())
        nova = ficha_base()
        nova["pesonagem"]["nome"] = "Outra"
        s.aplicar("motor", lambda f: {"ficha": nova})
        assert s.ficha["pesonagem"]["nome"] == "Outra"
        s.desfazer()
        assert s.ficha["pesonagem"]["nome"] == "Teste"

    def test_salvar_e_reabrir(self, tmp_path):
        s = Sessao()
        s.definir(ficha_base(), tmp_path / "a.zip")
        s.aplicar("x", edicao.definir_nome, "Zé")
        s.salvar()
        assert not s.modificada
        s2 = Sessao()
        s2.abrir(tmp_path / "a.zip")
        assert s2.ficha["pesonagem"]["nome"] == "Zé"

    def test_salvar_sem_destino(self):
        s = Sessao()
        s.definir(ficha_base())
        with pytest.raises(SessaoError):
            s.salvar()


# ── catálogo e backend (sem rodar o Flutter) ──────────────────────
@pytest.fixture
def projeto_falso(tmp_path):
    (tmp_path / "pubspec.yaml").write_text("name: fabrica_do_multiverso\n")
    (tmp_path / "assets/poderes").mkdir(parents=True)
    (tmp_path / "assets/poderes/efeitos.json").write_text(json.dumps([
        {"e_id": "E013", "efeito": "Dano", "custo_base": 1, "acao": 1, "alcance": 1,
         "duracao": 1, "class": "EfeitoDano", "modificadores": [{"m_id": "ED001", "nome": "Incurável"}]},
        {"e_id": "E026", "efeito": "Mover Objetos", "custo_base": 2, "acao": 1, "alcance": 2,
         "duracao": 2, "class": "Efeito"}]))
    (tmp_path / "assets/poderes/modificadores.json").write_text(json.dumps(
        {"gerais": [{"m_id": "E049", "nome": "Área", "custo_base": 1}]}))
    (tmp_path / "assets/vantagens.json").write_text(json.dumps(
        [{"id": "V021", "nome": "ATAQUE PODEROSO", "graduado": False}]))
    efeitos = json.loads((tmp_path / "assets/poderes/efeitos.json").read_text())
    efeitos += [
        {"e_id": "PB01", "efeito": "Habilidade Aumentada", "custo_base": 2, "acao": 3,
         "alcance": 0, "duracao": 3, "grupoOpt": "habilidades", "class": "EfeitoBonus"},
        {"e_id": "E030", "efeito": "Proteção", "custo_base": 1, "acao": 0, "alcance": 0,
         "duracao": 0, "bonusTamanho": [{"multiplicador": 1, "alvo": "D004"}],
         "class": "EfeitoCrescimento"},
        {"e_id": "E020", "efeito": "Imunidade", "acao": 0, "alcance": 0, "duracao": 0,
         "class": "EfeitoCompra", "opt": [{"ID": "OP01", "desc": "Envelhecimento", "valor": 1},
                                          {"ID": "OP02", "desc": "Doença", "valor": 2}]},
    ]
    (tmp_path / "assets/poderes/efeitos.json").write_text(json.dumps(efeitos))
    (tmp_path / "assets/habilidades.json").write_text(json.dumps(
        [{"id": i, "nome": n, "valor": 0} for i, n in edicao.HABILIDADES.items()]))
    return tmp_path


class TestCatalogo:
    def test_efeitos_busca(self, projeto_falso):
        assert [e["id"] for e in catalogo.efeitos(projeto_falso, "dano")] == ["E013"]
        assert catalogo.efeitos(projeto_falso, "E026")[0]["alcance"] == "À Distância"

    def test_modificadores_proprios_primeiro(self, projeto_falso):
        ms = catalogo.modificadores(projeto_falso, efeito="E013")
        assert [m["m_id"] for m in ms] == ["ED001", "E049"]

    def test_vantagens_sem_acento(self, projeto_falso):
        assert catalogo.vantagens(projeto_falso, "poderoso")[0]["id"] == "V021"

    def test_catalogo_desconhecido(self, projeto_falso):
        with pytest.raises(KeyError):
            catalogo.carregar(projeto_falso, "xyz")


class TestBackend:
    def test_localiza_projeto_explicito(self, projeto_falso):
        assert fabrica_backend.localizar_projeto(str(projeto_falso)) == projeto_falso.resolve()

    def test_localiza_por_variavel(self, projeto_falso, monkeypatch):
        monkeypatch.setenv("FABRICA_PROJETO", str(projeto_falso))
        assert fabrica_backend.localizar_projeto() == projeto_falso.resolve()

    def test_runner_existe(self):
        assert fabrica_backend.RUNNER_ORIGEM.is_file()

    def test_instala_runner(self, projeto_falso):
        destino = fabrica_backend._instala_runner(projeto_falso)
        assert destino.read_bytes() == fabrica_backend.RUNNER_ORIGEM.read_bytes()

    def test_flutter_ausente(self, monkeypatch):
        monkeypatch.delenv("FABRICA_FLUTTER", raising=False)
        monkeypatch.setattr(fabrica_backend.shutil, "which", lambda _: None)
        with pytest.raises(fabrica_backend.BackendError, match="Flutter"):
            fabrica_backend.localizar_flutter()


# ── poderes: tradução de argumentos para ações do motor ───────────
class TestPoderes:
    def test_acao_alcance_duracao_por_nome_ou_numero(self):
        assert poderes.acao("Reação") == 4 and poderes.acao("padrao") == 1
        assert poderes.alcance("à distância") == 2 and poderes.alcance("distancia") == 2
        assert poderes.alcance("3") == 3
        assert poderes.duracao("Contínuo") == 4
        with pytest.raises(edicao.EdicaoError, match="Opções"):
            poderes.alcance("longe")

    def test_pacote_e_removivel(self):
        assert poderes.pacote("alternativo") == "P003"
        assert poderes.pacote("dinâmico") == "P004"
        assert poderes.pacote("lig") == "P005"
        assert poderes.pacote("p002") == "P002"
        assert poderes.removivel("facilmente") == 2 and poderes.removivel("0") == 0
        with pytest.raises(edicao.EdicaoError):
            poderes.pacote("caixa")
        with pytest.raises(edicao.EdicaoError):
            poderes.removivel("3")

    def test_salvamento_canonico(self):
        assert poderes.salvamento("resistencia") == "Resistência"
        assert poderes.salvamento("VONTADE") == "Vontade"
        assert poderes.salvamento("Percepção") == "Percepção"

    def test_condicao(self):
        assert poderes.condicao("2:Atordoado") == {"t": "condicao", "grau": 2, "valor": "Atordoado"}
        with pytest.raises(edicao.EdicaoError, match="GRAU:TEXTO"):
            poderes.condicao("Tonto")

    def test_ordem_das_acoes_de_edicao(self):
        acoes = poderes.acoes_edicao(acao_="reacao", alcance_="distancia", duracao_="continuo",
                                     reacao="ao ser tocado", ataque=True, acerto=2, forca=False,
                                     resistido="fortitude", grau_limitado_="sem-terceiro",
                                     condicoes=["1:Tonto"])
        assert [a["t"] for a in acoes] == ["ataque", "duracao", "acao", "alcance", "reacao",
                                           "grau_limitado", "condicao", "acerto", "forca",
                                           "resistido"]
        assert acoes[-1]["valor"] == "Fortitude"
        assert poderes.acoes_edicao() == []

    def test_modificadores_por_id_nome_e_texto(self, projeto_falso):
        acoes = poderes.mods_adicionar(projeto_falso, "E013", ["area:2:cone", "ED001"])
        assert acoes == [{"t": "mod_add", "id": "E049", "grad": 2, "texto": "cone"},
                         {"t": "mod_add", "id": "ED001", "grad": 1}]
        with pytest.raises(edicao.EdicaoError, match="não existe"):
            poderes.mods_adicionar(projeto_falso, "E013", ["Voo"])

    def test_modificador_do_poder(self):
        p = {"nome": "R", "modificadores": [{"m_id": "E049", "nome": "Área"}]}
        assert poderes.modificador_do_poder(p, "área") == "E049"
        with pytest.raises(edicao.EdicaoError):
            poderes.modificador_do_poder({"nome": "R", "modificadores": []}, "E049")

    def test_opcoes_por_nome(self, projeto_falso):
        assert poderes.opcoes_adicionar(projeto_falso, "E020", ["doenca", "OP01:velhice"]) == [
            {"t": "opt_add", "id": "OP02"}, {"t": "opt_add", "id": "OP01", "texto": "velhice"}]
        with pytest.raises(edicao.EdicaoError, match="não existe"):
            poderes.opcao_id(projeto_falso, "E020", "Fogo")

    def test_alvos(self, projeto_falso):
        hab = poderes.efeito_do_poder(projeto_falso, {"e_id": "PB01"})
        assert poderes.alvos_adicionar(projeto_falso, hab, ["forca:4", "AGI"]) == [
            {"t": "alvo_add", "id": "FOR", "valor": 4}, {"t": "alvo_add", "id": "AGI", "valor": 1}]
        prot = poderes.efeito_do_poder(projeto_falso, {"e_id": "E030"})
        with pytest.raises(edicao.EdicaoError, match="graduação"):
            poderes.alvo_id(projeto_falso, prot, "D004")

    def test_resumo(self):
        pac = {"nome": "Arsenal", "efeito": "Efeitos Alternativos", "class": "PacotesEfeitos",
               "tipo": "E", "custo": 14, "idCriacao": "A1", "efeitos": [{}, {}]}
        assert poderes.resumo(pac, "0") == {
            "indice": "0", "nome": "Arsenal", "efeito": "Efeitos Alternativos", "custo": 14,
            "idCriacao": "A1", "tipo": "E", "removivel": 0, "efeitos": 2}
        dano = {"nome": "Raio", "efeito": "Dano", "class": "EfeitoDano", "graduacao": 8,
                "acao": 1, "alcance": 2, "duracao": 1, "acerto": 2, "resistido": ["Fortitude", ""],
                "modificadores": [{"m_id": "E049", "nome": "Área", "grad": 1, "text_desc": "cone"}],
                "custo": 33, "idCriacao": "P1"}
        r = poderes.resumo(dano)
        assert r["alcance"] == "À Distância" and r["acerto"] == 2
        assert r["resistido"] == ["Fortitude"]
        assert r["modificadores"] == ["E049 Área(1) “cone”"]
        assert "condicoes" not in r and "alvos" not in r
