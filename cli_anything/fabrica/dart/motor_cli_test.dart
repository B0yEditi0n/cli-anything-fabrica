// Ponte entre o cli-anything-fabrica e o motor de regras do aplicativo.
//
// Rodado com `flutter test` dentro do projeto fabrica_do_multiverso, para que
// os cálculos usem o mesmo código (lib/script) e os mesmos catálogos (assets)
// do aplicativo. Nada de regra é reimplementado em Python.
//
// Entrada: variável de ambiente FABRICA_CLI_REQ com o caminho de um JSON
//   {"op": "...", "ficha": {...}, ...parâmetros}
// Saída: o JSON de resposta é gravado em req["saida"].
//   {"ok": true, ...} ou {"ok": false, "erro": "..."}
//
// Poderes: `poder-novo`, `pacote-novo`, `poder-editar` (lista de ações, ver
// _aplicaAcao), `poder-graduacao` e `poder-duplicar` localizam o poder pelo
// idCriacao em qualquer nível da árvore de pacotes.

import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';

import 'package:fabrica_do_multiverso/screens/components/printer.dart';
import 'package:fabrica_do_multiverso/script/defesas/lib_defesas.dart';
import 'package:fabrica_do_multiverso/script/ficha.dart';
import 'package:fabrica_do_multiverso/script/habilidades/lib_habilidades.dart';
import 'package:fabrica_do_multiverso/script/importacao/importa_poder_supremo.dart';
import 'package:fabrica_do_multiverso/script/pericias/lib_pericias.dart';
import 'package:fabrica_do_multiverso/script/poderes/lib_areaCopia.dart';
import 'package:fabrica_do_multiverso/script/poderes/lib_custos.dart';
import 'package:fabrica_do_multiverso/script/poderes/lib_efeitos.dart';
import 'package:fabrica_do_multiverso/script/poderes/lib_pacoteEfeitos.dart';
import 'package:fabrica_do_multiverso/script/printer/tema_ficha.dart';
import 'package:fabrica_do_multiverso/script/vantagens/lib_vantagens.dart';

Future<void> _carregaFicha(Map? ficha) async {
  personagem = Ficha();
  await personagem.init();
  if (ficha != null && ficha.isNotEmpty) {
    // Cópia profunda: o motor altera os mapas no lugar
    await personagem.reInit(jsonDecode(jsonEncode(ficha)));
  }
}

Map _fichaAtual() => jsonDecode(jsonEncode(personagem.returnObjJson()));

Map _analise() {
  List habilidades = personagem.habilidades.listHab.map((h) {
    Habilidade o = Habilidade();
    o.initObject(h);
    return {
      "id": h["id"],
      "nome": h["nome"],
      "valor": h["valor"],
      "total": o.valorTotal(),
      "ausente": h["ausente"] ?? false,
    };
  }).toList();

  List defesas = personagem.defesas.listaDefesas.map((d) {
    int total = d["id"] == "D004"
        ? Resistencia().init(d).bonusTotal()
        : Defesa().init(d).bonusTotal();
    return {"id": d["id"], "nome": d["nome"], "valor": d["valor"], "total": total};
  }).toList();

  List pericias = personagem.pericias.ListaPercias.map((p) {
    Pericia o = Pericia();
    o.init(p);
    return {
      "id": p["id"],
      "nome": p["nome"],
      "idHab": p["idHab"],
      "valor": p["valor"],
      "total": o.bonusTotal(),
    };
  }).toList();

  return {
    "nome": personagem.nomePersonagem,
    "np": personagem.np,
    "npAtual": personagem.npAtual,
    "iniciativa": personagem.iniciativa(),
    "pontos": personagem.resumoPontos(),
    "erros": ValidaNpPersonagem().validacaoGeral(),
    "habilidades": habilidades,
    "defesas": defesas,
    "pericias": pericias,
  };
}

dynamic _asset(String caminho) =>
    jsonDecode(File('assets/$caminho').readAsStringSync());

Map _efeitoCatalogo(String id) {
  Map? base = (_asset('poderes/efeitos.json') as List)
      .cast<Map?>()
      .firstWhere((e) => e!["e_id"] == id, orElse: () => null);
  if (base == null) throw StateError('Efeito "$id" não existe');
  return base;
}

/// Modificador do catálogo que o efeito pode receber: os próprios do efeito
/// e os grupos que a tela "Adicionar Modificador" oferece a ele
/// (Efeito.gruposModificadores).
Map _modificadorPara(Efeito poder, String id) {
  Map base = poder.returnObjDefault();
  for (Map m in (base["modificadores"] ?? [])) {
    if ((m["m_id"] ?? m["e_id"]) == id) return jsonDecode(jsonEncode(m));
  }
  Map grupos = _asset('poderes/modificadores.json');
  List<String> permitidos = Efeito.gruposModificadores(poder);
  for (String g in permitidos) {
    for (Map m in grupos[g] ?? []) {
      if (m["m_id"] == id) return jsonDecode(jsonEncode(m));
    }
  }
  bool existe = grupos.values.any((g) => (g as List).any((m) => m["m_id"] == id)) ||
      (_asset('poderes/efeitos.json') as List).any((e) =>
          (e["modificadores"] ?? []).any((m) => (m["m_id"] ?? m["e_id"]) == id));
  if (!existe) throw StateError('Modificador "$id" não está no catálogo');
  throw StateError('Modificador "$id" não é oferecido para ${base["efeito"]} '
      '(grupos: ${permitidos.join(", ")} e os próprios do efeito)');
}

// ── árvore de poderes ─────────────────────────────────────────────
// Pacotes que cada tipo de pacote aceita dentro de si (mesma regra de
// popup_addPoderes.dart e AreaDeCopia). Efeitos são aceitos em qualquer um.
const Map<String, List<String>> _pacotesAceitos = {
  "": ["R", "E", "D", "L"], // lista principal: qualquer pacote
  "E": ["L"],
  "D": ["L"],
  "R": ["E", "D", "L"],
  "F": ["E", "D", "L"],
  "L": [],
};

const Map<String, String> _nomesTipo = {
  "E": "Efeitos Alternativos",
  "D": "Efeitos Alternativos Dinâmicos",
  "R": "Pacote de Efeitos",
  "F": "Forma",
  "L": "Efeitos Ligados",
};

bool _ePacote(Map p) =>
    ["PacotesEfeitos", "EfeitosAlternativos"].contains(p["class"]);

class _Local {
  final List lista; // lista que contém o poder
  final int indice;
  final List<Map> pacotes; // pacotes acima dele, da raiz para dentro
  _Local(this.lista, this.indice, this.pacotes);
  Map get item => lista[indice];
}

_Local? _procura(List lista, String id, List<Map> acima) {
  for (int i = 0; i < lista.length; i++) {
    Map p = lista[i];
    if (p["idCriacao"] == id) return _Local(lista, i, acima);
    if (_ePacote(p)) {
      _Local? r = _procura(p["efeitos"] ?? [], id, [...acima, p]);
      if (r != null) return r;
    }
  }
  return null;
}

_Local _localiza(String? id) {
  if (id == null || id.isEmpty) throw StateError('Poder sem idCriacao');
  _Local? r = _procura(personagem.poderes.poderesLista, id, []);
  if (r == null) throw StateError('Poder "$id" não encontrado');
  return r;
}

/// Atualiza o custo gravado nos pacotes (o app grava o custo do pacote
/// ao sair da tela dele; aqui depois de cada alteração interna).
void _recalculaPacotes(List<Map> pacotes) {
  for (Map p in pacotes.reversed) {
    p["custo"] = CustoPoderes.custoItem(p);
  }
}

/// Destino de um poder novo: lista principal (dentro = null/"") ou a lista
/// de um pacote. Devolve (lista, tipo do pacote, id do pacote, pacotes acima).
({List lista, String tipo, String? id, List<Map> pacotes}) _destino(
    String? dentro) {
  if (dentro == null || dentro.isEmpty) {
    return (lista: personagem.poderes.poderesLista, tipo: "", id: null, pacotes: []);
  }
  _Local l = _localiza(dentro);
  Map pac = l.item;
  if (!_ePacote(pac)) {
    throw StateError('"${pac["nome"]}" não é um pacote');
  }
  pac["efeitos"] ??= [];
  return (
    lista: pac["efeitos"],
    tipo: "${pac["tipo"]}",
    id: pac["idCriacao"],
    pacotes: [...l.pacotes, pac]
  );
}

void _confereAninhamento(Map novo, String tipoDestino) {
  if (!_ePacote(novo) || tipoDestino.isEmpty) return;
  String tipo = "${novo["tipo"]}";
  List<String> aceitos = _pacotesAceitos[tipoDestino] ?? [];
  if (aceitos.contains(tipo)) return;
  String destino = _nomesTipo[tipoDestino] ?? tipoDestino;
  String complemento = aceitos.isEmpty
      ? "só aceita efeitos"
      : "só aceita efeitos e ${aceitos.map((t) => _nomesTipo[t]).join(", ")}";
  throw StateError(
      '${_nomesTipo[tipo] ?? tipo} não pode ficar dentro de $destino: $destino $complemento');
}

/// Insere um poder novo no destino, com a regra de PacotesEfeitos.addPoder:
/// efeitos de bônus dentro de arranjos ficam ligados ao arranjo.
Map _insere(Map novo, String? dentro) {
  var d = _destino(dentro);
  _confereAninhamento(novo, d.tipo);
  if (["L", "D", "E"].contains(d.tipo) &&
      ["EfeitoBonus", "EfeitoCrescimento"].contains(novo["class"])) {
    novo["idArranjo"] = d.id;
  }
  d.lista.add(novo);
  _recalculaPacotes(d.pacotes);
  return {"indice": d.lista.length - 1};
}

// ── edição de um efeito ───────────────────────────────────────────
const List<String> _salvamentosDano = ["Resistência", "Vontade", "Fortitude"];

String _nomeAcao(int v) =>
    const ["Nenhuma", "Padrão", "Movimento", "Livre", "Reação"][v];
String _nomeAlcance(int v) =>
    const ["Pessoal", "Perto", "À Distância", "Percepção", "Graduação"][v];
String _nomeDuracao(int v) => const [
      "Permanente", "Instantâneo", "Concentração", "Sustentado", "Contínuo"
    ][v];

T _exige<T>(Efeito poder, String oque) {
  if (poder is T) return poder as T;
  throw StateError('${poder.returnObjDefault()["efeito"]} não tem $oque');
}

Map _modDoPoder(Efeito poder, String id) {
  List mods = poder.retornaObj()["modificadores"];
  Map? m = mods.cast<Map?>().firstWhere(
      (m) => (m!["m_id"] ?? m["e_id"]) == id,
      orElse: () => null);
  if (m == null) throw StateError('O poder não tem o modificador "$id"');
  return m;
}

int _gradModificador(Map mod, Efeito poder, dynamic valor) {
  int grad = (valor ?? 1) as int;
  int limite = Efeito.limiteModificador(mod, poder.returnGraduacao());
  if (grad < 1 || grad > limite) {
    throw StateError('${mod["nome"]} aceita de 1 a $limite graduação(ões)');
  }
  return grad;
}

/// Aplica uma ação de edição, com as mesmas regras da tela de edição
/// (ScreenEditorPoderes) e os métodos do próprio motor.
void _aplicaAcao(Efeito poder, Map a) {
  Map padrao = poder.returnObjDefault();
  String efeito = "${padrao["efeito"]}";
  switch (a["t"]) {
    case "nome":
      poder.nome = "${a["valor"]}";
      return;

    case "descricao":
      poder.desc = "${a["valor"]}";
      return;

    case "graduacao":
      int g = a["valor"];
      if (poder is EfeitoBonus && poder is! EfeitoCrescimento) {
        throw StateError('A graduação de $efeito é a soma dos alvos: use `poder alvo`');
      }
      if (poder is EfeitoCompra && poder.opt.isNotEmpty) {
        throw StateError('A graduação de $efeito vem das opções: use `poder opcao`');
      }
      if (g < 1) throw StateError('Graduação deve ser ≥ 1');
      poder.setGrad(g);
      return;

    case "duracao":
      int v = a["valor"];
      poder.alteraDuracao(v);
      if (poder.retornaObj()["duracao"] != v) {
        throw StateError('$efeito (duração padrão ${_nomeDuracao(padrao["duracao"])}) '
            'não pode ficar ${_nomeDuracao(v)}');
      }
      return;

    case "acao":
      int v = a["valor"];
      poder.alteraAcao(v);
      if (poder.retornaObj()["acao"] != v) {
        throw StateError('$efeito (ação padrão ${_nomeAcao(padrao["acao"])}) '
            'não pode usar ação ${_nomeAcao(v)}');
      }
      return;

    case "alcance":
      int v = a["valor"];
      poder.alteraAlcance(v);
      if (poder.retornaObj()["alcance"] != v) {
        throw StateError('$efeito (alcance padrão ${_nomeAlcance(padrao["alcance"])}) '
            'não pode ter alcance ${_nomeAlcance(v)}');
      }
      return;

    case "reacao":
      if (poder.retornaObj()["acao"] != 4) {
        throw StateError('A circunstância gatilho só vale para ação Reação');
      }
      poder.descReacao = "${a["valor"]}";
      return;

    case "ataque":
      if (padrao["alcance"] != 0) {
        throw StateError('Só efeitos de alcance pessoal podem virar ataque; '
            '$efeito já age sobre um alvo');
      }
      poder.definirComoAtaque(a["valor"] == true);
      return;

    case "acerto":
      EfeitoOfensivo o = _exige<EfeitoOfensivo>(poder, "bônus de acerto");
      if (o.retornaObj()["alcance"] == 3) {
        throw StateError('Efeitos de alcance Percepção não fazem teste de acerto');
      }
      o.addBonus(a["valor"] as int);
      return;

    case "forca":
      _exige<EfeitoDano>(poder, "a opção Baseado em Força").baseadoForca =
          a["valor"] == true;
      return;

    case "resistido":
      EfeitoOfensivo o = _exige<EfeitoOfensivo>(poder, "salvamento");
      String v = "${a["valor"]}";
      if (o is EfeitoDano && !_salvamentosDano.contains(v)) {
        throw StateError('Dano é resistido por ${_salvamentosDano.join(", ")}');
      }
      o.resistido = [v, o.resistido.length > 1 ? o.resistido[1] : ""];
      return;

    case "superado":
      EfeitoOfensivo o = _exige<EfeitoOfensivo>(poder, "salvamento");
      if (o is EfeitoDano) {
        throw StateError('Dano não tem o campo "superado por"');
      }
      o.resistido = [o.resistido.isNotEmpty ? o.resistido[0] : "", "${a["valor"]}"];
      return;

    case "grau_limitado":
      _exige<EfeitoAflicao>(poder, "graus de condição").setLimiteGrau(a["valor"]);
      return;

    case "condicao":
      EfeitoAflicao af = _exige<EfeitoAflicao>(poder, "condições");
      int grau = a["grau"];
      if (grau < 1 || grau > 3) throw StateError('Grau de condição vai de 1 a 3');
      if (!af.condicaoAtiva(grau - 1)) {
        throw StateError('O ${grau}º grau não existe com a limitação de grau atual');
      }
      af.addCondicao(grau - 1, "${a["valor"]}");
      return;

    case "mod_add":
      String id = "${a["id"]}";
      if ((poder.retornaObj()["modificadores"] as List)
          .any((m) => (m["m_id"] ?? m["e_id"]) == id)) {
        throw StateError('O poder já tem o modificador "$id"');
      }
      Map mod = _modificadorPara(poder, id);
      mod["m_id"] ??= mod["e_id"];
      mod["grad"] = _gradModificador(mod, poder, a["grad"]);
      if (a["texto"] != null) mod["text_desc"] = "${a["texto"]}";
      poder.addModificador(mod);
      return;

    case "mod_rm":
      Map mod = _modDoPoder(poder, "${a["id"]}");
      (poder.retornaObj()["modificadores"] as List).remove(mod);
      return;

    case "mod_grad":
      Map mod = _modDoPoder(poder, "${a["id"]}");
      mod["grad"] = _gradModificador(mod, poder, a["grad"]);
      return;

    case "mod_texto":
      _modDoPoder(poder, "${a["id"]}")["text_desc"] = "${a["valor"]}";
      return;

    case "opt_add":
      EfeitoEscolha es = _exige<EfeitoEscolha>(poder, "opções");
      String id = "${a["id"]}";
      Map? opt = (padrao["opt"] as List? ?? []).cast<Map?>().firstWhere(
          (x) => x!["ID"] == id, orElse: () => null);
      if (opt == null) throw StateError('Opção "$id" não existe em $efeito');
      if (es.opt.any((o) => o["ID"] == id)) {
        throw StateError('O poder já tem a opção "$id"');
      }
      es.addOpt(Map.from(opt));
      if (a["texto"] != null) es.setOptDesc(id, "${a["texto"]}");
      return;

    case "opt_rm":
      EfeitoEscolha es = _exige<EfeitoEscolha>(poder, "opções");
      if (!es.opt.any((o) => o["ID"] == a["id"])) {
        throw StateError('O poder não tem a opção "${a["id"]}"');
      }
      es.rmOpt(a["id"]);
      return;

    case "opt_texto":
      EfeitoEscolha es = _exige<EfeitoEscolha>(poder, "opções");
      if (!es.opt.any((o) => o["ID"] == a["id"])) {
        throw StateError('O poder não tem a opção "${a["id"]}"');
      }
      es.setOptDesc(a["id"], "${a["valor"]}");
      return;

    case "alvo_add":
      if (poder is! EfeitoBonus || poder is EfeitoCrescimento) {
        throw StateError('$efeito não tem alvos escolhidos '
            '${poder is EfeitoCrescimento ? "(vêm da graduação)" : ""}');
      }
      String id = "${a["id"]}";
      List alvos = _asset('${padrao["grupoOpt"]}.json');
      Map? alvo = alvos.cast<Map?>().firstWhere((x) => x!["id"] == id,
          orElse: () => null);
      if (alvo == null) {
        throw StateError('"$id" não é um alvo de $efeito (${padrao["grupoOpt"]})');
      }
      int valor = a["valor"];
      if (valor < 1) throw StateError('O valor do alvo deve ser ≥ 1');
      poder.addBonus({...Map.from(alvo), "valor": valor});
      poder.returnBonusList();
      return;

    case "alvo_rm":
      if (poder is! EfeitoBonus || poder is EfeitoCrescimento) {
        throw StateError('$efeito não tem alvos escolhidos');
      }
      int i = poder.returnBonusList().indexWhere((b) => b["id"] == a["id"]);
      if (i < 0) throw StateError('O poder não tem o alvo "${a["id"]}"');
      poder.removeIndexBonus(i);
      poder.returnBonusList();
      return;
  }
  throw StateError('Ação de edição desconhecida: ${a["t"]}');
}

/// Edita o poder (em qualquer nível) aplicando as ações em ordem.
Future<Map> _editaPoder(String id, List acoes) async {
  _Local l = _localiza(id);
  Map atual = l.item;

  if (_ePacote(atual)) {
    for (Map a in acoes) {
      switch (a["t"]) {
        case "nome":
          atual["nome"] = "${a["valor"]}";
          break;
        case "removivel":
          int v = a["valor"];
          if (atual["tipo"] != "R" || CustoPoderes.eEquipamento(atual)) {
            throw StateError('Removível só vale para Pacote de Efeitos (não equipamento)');
          }
          if (![0, 1, 2].contains(v)) {
            throw StateError('Removível: 0 (não), 1 (removível) ou 2 (facilmente)');
          }
          atual["removivel"] = v;
          break;
        default:
          throw StateError('Pacotes não aceitam "${a["t"]}": edite um efeito interno');
      }
    }
    _recalculaPacotes([...l.pacotes, atual]);
    return atual;
  }

  // Cópia: se alguma ação falhar, a ficha não fica pela metade
  Map copia = jsonDecode(jsonEncode(atual));
  Efeito poder = await Efeito.init(copia);
  for (Map a in acoes) {
    _aplicaAcao(poder, a);
  }
  // Crescimento e Proteção: os bônus seguem a graduação
  if (poder is EfeitoCrescimento) poder.returnBonusList();

  Map novo = {...copia, ...poder.retornaObj()};
  l.lista[l.indice] = novo;
  _recalculaPacotes(l.pacotes);
  return novo;
}

Future<Map> _executa(Map req) async {
  String op = req["op"];
  switch (op) {
    case "nova":
      await _carregaFicha(null);
      personagem.nomePersonagem = (req["nome"] ?? "").toString();
      if (req["np"] != null) personagem.np = req["np"];
      return {"ficha": _fichaAtual()};

    case "normalizar":
      await _carregaFicha(req["ficha"]);
      return {"ficha": _fichaAtual()};

    case "analisar":
      await _carregaFicha(req["ficha"]);
      return {"analise": _analise()};

    case "poder-novo":
      await _carregaFicha(req["ficha"]);
      Map base = _efeitoCatalogo("${req["efeito"]}");
      Efeito poder = Efeito.porClasse(base["class"]);
      await poder.instanciarMetodo(
          (req["nome"] ?? base["efeito"]).toString(), base["e_id"]);
      Map obj = poder.retornaObj();
      Map pos = _insere(obj, req["dentro"]);
      // Parâmetros antigos viram ações; a ordem é a da tela de edição
      List acoes = [
        if (req["graduacao"] != null) {"t": "graduacao", "valor": req["graduacao"]},
        for (Map o in req["opcoes"] ?? [])
          {"t": "opt_add", "id": o["id"], "texto": o["texto"]},
        for (Map m in req["modificadores"] ?? [])
          {"t": "mod_add", "id": m["m_id"], "grad": m["grad"], "texto": m["desc"]},
        if (req["descricao"] != null) {"t": "descricao", "valor": req["descricao"]},
        ...(req["acoes"] ?? []),
      ];
      Map novo = await _editaPoder(obj["idCriacao"], acoes);
      return {
        "ficha": _fichaAtual(),
        "poder": jsonDecode(jsonEncode(novo)),
        ...pos,
      };

    case "pacote-novo":
      await _carregaFicha(req["ficha"]);
      List pacotes = _asset('poderes/pacotes.json');
      Map? base = pacotes.cast<Map?>().firstWhere(
          (p) => p!["e_id"] == req["pacote"],
          orElse: () => null);
      if (base == null) throw StateError('Pacote "${req["pacote"]}" não existe');
      PacotesEfeitos pac = PacotesEfeitos();
      await pac.instanciarMetodo({
        "nome": (req["nome"] ?? "").toString(),
        "tipo": base["tipo"],
        "efeito": base["efeito"],
        "efeitos": [],
        "removivel": base["removivel"] ?? 0,
      });
      Map obj = pac.retornaObj();
      Map pos = _insere(obj, req["dentro"]);
      if (req["removivel"] != null) {
        await _editaPoder(obj["idCriacao"], [
          {"t": "removivel", "valor": req["removivel"]}
        ]);
      }
      return {
        "ficha": _fichaAtual(),
        "poder": jsonDecode(jsonEncode(_localiza(obj["idCriacao"]).item)),
        ...pos,
      };

    case "poder-editar":
      await _carregaFicha(req["ficha"]);
      Map novo = await _editaPoder(req["idCriacao"], req["acoes"] ?? []);
      return {"ficha": _fichaAtual(), "poder": jsonDecode(jsonEncode(novo))};

    case "poder-graduacao":
      await _carregaFicha(req["ficha"]);
      Map novo = await _editaPoder(req["idCriacao"], [
        {"t": "graduacao", "valor": req["graduacao"]}
      ]);
      return {"ficha": _fichaAtual(), "poder": jsonDecode(jsonEncode(novo))};

    case "poder-duplicar":
      await _carregaFicha(req["ficha"]);
      _Local origem = _localiza(req["idCriacao"]);
      // Sem "dentro": no mesmo lugar do original; "" = lista principal
      String? dentro = req.containsKey("dentro")
          ? req["dentro"]
          : (origem.pacotes.isEmpty ? null : origem.pacotes.last["idCriacao"]);
      var d = _destino(dentro);
      AreaDeCopia.copiar(origem.item);
      String? recusa = AreaDeCopia.motivoRecusa(d.tipo.isEmpty ? null : d.tipo);
      if (recusa != null) throw StateError(recusa);
      Map copia = AreaDeCopia.colar(
          idPacoteDestino: d.id, tipoDestino: d.tipo.isEmpty ? null : d.tipo);
      AreaDeCopia.limpar();
      if (req["nome"] != null) copia["nome"] = req["nome"].toString();
      d.lista.add(copia);
      _recalculaPacotes(d.pacotes);
      return {
        "ficha": _fichaAtual(),
        "poder": jsonDecode(jsonEncode(copia)),
        "indice": d.lista.length - 1,
      };

    case "vantagem-nova":
      await _carregaFicha(req["ficha"]);
      List catalogo = jsonDecode(File('assets/vantagens.json').readAsStringSync());
      Map? base = catalogo.cast<Map?>().firstWhere(
          (v) => v!["id"] == req["id"],
          orElse: () => null);
      if (base == null) throw StateError('Vantagem "${req["id"]}" não existe');
      Map entrada = Map.from(base);
      Vantagem v = Vantagem().init(entrada);
      entrada["graduacao"] =
          v.graduado ? v.limitaGraduacao(req["graduacao"] ?? 1) : 1;
      entrada["txtDec"] = (req["texto"] ?? "").toString();
      Map obj = Vantagem().init(entrada).returnObj();
      personagem.vantagens.listaVantagens.add(obj);
      return {"ficha": _fichaAtual(), "vantagem": jsonDecode(jsonEncode(obj))};

    case "pdf":
      await _carregaFicha(req["ficha"]);
      TemaFicha tema = TemaFicha.presets[req["tema"] ?? "Padrão"] ??
          TemaFicha.padrao;
      Uint8List img = req["imagem"] != null && req["imagem"] != ""
          ? File(req["imagem"]).readAsBytesSync()
          : Uint8List(0);
      Uint8List bytes = await Printer.gerarBytes(img, tema: tema);
      File(req["destino"]).writeAsBytesSync(bytes);
      return {"destino": req["destino"], "bytes": bytes.length};

    case "importar-poder-supremo":
      Map portfolio = jsonDecode(File(req["arquivo"]).readAsStringSync());
      if (!PoderSupremo.reconhece(portfolio)) {
        throw StateError("O arquivo não é um portfólio do Poder Supremo");
      }
      String? recusa = PoderSupremo.motivoRecusa(portfolio);
      if (recusa != null) throw StateError(recusa);
      await _carregaFicha(null);
      ResultadoImportacao r =
          await PoderSupremo.converter(portfolio, req["indice"] ?? 0);
      String? imagem;
      if (r.imagem.isNotEmpty && req["imagem_destino"] != null) {
        File(req["imagem_destino"]).writeAsBytesSync(r.imagem);
        imagem = req["imagem_destino"];
      }
      return {
        "ficha": jsonDecode(jsonEncode(r.ficha)),
        "avisos": r.avisos,
        "personagens": PoderSupremo.nomesPersonagens(portfolio),
        "imagem": imagem,
      };

    case "lote":
      // Várias operações num só processo; cada uma recebe a ficha da
      // anterior quando não traz a sua. Para na primeira falha.
      // "idCriacao"/"dentro" = "$N" apontam para o poder criado pela op N.
      Map? ficha = req["ficha"];
      List resultados = [];
      for (Map original in req["ops"] ?? []) {
        Map sub = {...original};
        for (String k in ["idCriacao", "dentro"]) {
          var m = RegExp(r'^\$(\d+)$').firstMatch("${sub[k]}");
          if (m != null) {
            sub[k] = resultados[int.parse(m.group(1)!)]["poder"]["idCriacao"];
          }
        }
        Map r;
        try {
          r = await _executa({if (ficha != null) "ficha": ficha, ...sub});
        } catch (e) {
          throw StateError(
              'Operação ${resultados.length} (${sub["op"]}): ${"$e".replaceFirst("Bad state: ", "")}');
        }
        if (r["ficha"] is Map) ficha = r["ficha"];
        resultados.add({...r}..remove("ficha"));
      }
      return {"ficha": ficha, "resultados": resultados};

    case "temas":
      return {"temas": TemaFicha.presets.keys.toList()};
  }
  throw StateError('Operação desconhecida: $op');
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('cli-anything-fabrica', () async {
    String? caminho = Platform.environment["FABRICA_CLI_REQ"];
    if (caminho == null) {
      markTestSkipped("FABRICA_CLI_REQ ausente");
      return;
    }
    Map req = jsonDecode(File(caminho).readAsStringSync());
    Map resposta;
    try {
      resposta = {"ok": true, ...await _executa(req)};
    } catch (e, st) {
      resposta = {"ok": false, "erro": e.toString(), "stack": st.toString()};
    }
    File(req["saida"]).writeAsStringSync(jsonEncode(resposta));
  }, timeout: const Timeout(Duration(minutes: 5)));
}
