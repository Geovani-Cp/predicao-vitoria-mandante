"""Captura manual de odds pré-jogo da Scottish Premiership."""

import argparse
import json
import math
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


CASAS = ("williamhill", "virginbet", "livescorebet")
LIGA = "sports/soccer_spl"
RAIZ = Path(__file__).resolve().parent
COLUNAS = (
    "evento", "casa", "capturado_utc", "kickoff_utc", "mandante", "visitante",
    "odd_1", "odd_x", "odd_2", "odd_x2", "h2h_atualizado_utc", "x2_atualizado_utc",
)


def agora():
    return datetime.now(timezone.utc)


def em_utc(texto):
    valor = datetime.fromisoformat(texto)
    if valor.tzinfo is None:
        raise ValueError("Data da API sem fuso horário.")
    return valor.astimezone(timezone.utc)


def normalizar(rotulo):
    return " ".join(re.findall(r"\w+", rotulo.casefold()))


def preco(valor):
    if isinstance(valor, (int, float)) and math.isfinite(valor) and valor > 1:
        return float(valor)
    return None


def extrair_captura(evento, capturado):
    kickoff = em_utc(evento["commence_time"])
    if capturado >= kickoff:
        return {}

    mandante, visitante = evento["home_team"], evento["away_team"]
    visitante_normalizado = normalizar(visitante)
    rotulos_x2 = {"x2", "2x", f"{visitante_normalizado} or draw",
                  f"draw or {visitante_normalizado}"}
    casas_retornadas = {b["key"]: b for b in evento.get("bookmakers", [])}
    linhas = {}
    for casa in CASAS:
        linha = dict.fromkeys(COLUNAS)
        linha.update(
            evento=evento["id"], casa=casa, kickoff_utc=kickoff.isoformat(),
            capturado_utc=capturado.astimezone(timezone.utc).isoformat(timespec="microseconds"),
            mandante=mandante, visitante=visitante,
        )
        for mercado in casas_retornadas.get(casa, {}).get("markets", []):
            chave = mercado["key"]
            if chave not in {"h2h", "double_chance"}:
                continue
            atualizado = mercado.get("last_update")
            try:
                horario = em_utc(atualizado) if atualizado else None
            except (TypeError, ValueError):
                print(f"Aviso: mercado descartado ({casa}, {chave}): horário inválido.",
                      file=sys.stderr)
                continue
            if horario is not None and horario > capturado:
                continue
            registro = horario.isoformat() if horario else None
            escolhas = mercado.get("outcomes", [])
            if chave == "h2h":
                valores = {o["name"]: preco(o.get("price")) for o in escolhas}
                linha.update(odd_1=valores.get(mandante), odd_x=valores.get("Draw"),
                             odd_2=valores.get(visitante), h2h_atualizado_utc=registro)
            else:
                linha["odd_x2"] = next(
                    (preco(o.get("price")) for o in escolhas
                     if normalizar(o["name"]) in rotulos_x2), None,
                )
                linha["x2_atualizado_utc"] = registro
        linhas[casa] = linha
    return linhas


def salvar(banco, linhas):
    banco.parent.mkdir(parents=True, exist_ok=True)
    registros = completos = 0
    with closing(sqlite3.connect(banco)) as con, con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS capturas (
                evento TEXT NOT NULL, casa TEXT NOT NULL, capturado_utc TEXT NOT NULL,
                kickoff_utc TEXT NOT NULL, mandante TEXT NOT NULL, visitante TEXT NOT NULL,
                odd_1 REAL, odd_x REAL, odd_2 REAL, odd_x2 REAL,
                h2h_atualizado_utc TEXT, x2_atualizado_utc TEXT,
                PRIMARY KEY (evento, casa, capturado_utc)
            )
        """)
        colunas = ", ".join(COLUNAS)
        parametros = ", ".join(f":{coluna}" for coluna in COLUNAS)
        for linha in linhas.values():
            cursor = con.execute(
                f"INSERT INTO capturas ({colunas}) VALUES ({parametros}) "
                "ON CONFLICT (evento, casa, capturado_utc) DO NOTHING",
                linha,
            )
            registros += cursor.rowcount
            if cursor.rowcount and all(
                linha[k] is not None for k in ("odd_1", "odd_x", "odd_2", "odd_x2")
            ):
                completos += 1
    return registros, completos


def coletar(pedir, banco, limite, relogio=agora):
    jogos = pedir(f"{LIGA}/events")
    if not isinstance(jogos, list):
        raise ValueError("Lista de jogos em formato inesperado.")
    corte = relogio()
    futuros = sorted(
        (j for j in jogos if em_utc(j["commence_time"]) > corte),
        key=lambda j: em_utc(j["commence_time"]),
    )
    resumo = {"consultados": 0, "registros": 0, "completos": 0, "ja_iniciados": 0}
    for jogo in futuros:
        if resumo["consultados"] >= limite:
            break
        if em_utc(jogo["commence_time"]) <= relogio():
            resumo["ja_iniciados"] += 1
            continue
        evento = jogo["id"]
        dados = pedir(f"{LIGA}/events/{urllib.parse.quote(evento, safe='')}/odds",
                      bookmakers=",".join(CASAS), markets="h2h,double_chance",
                      oddsFormat="decimal")
        capturado = relogio()
        if not isinstance(dados, dict) or dados.get("id") != evento:
            raise ValueError("A API retornou odds de um evento inesperado.")
        linhas = extrair_captura(dados, capturado)
        resumo["consultados"] += 1
        if not linhas:
            resumo["ja_iniciados"] += 1
            continue
        registros, completos = salvar(banco, linhas)
        resumo["registros"] += registros
        resumo["completos"] += completos
    return resumo


class OddsAPI:
    def __init__(self, chave):
        self.chave = chave
        self.creditos = 0
        self.saldo = None

    def __call__(self, rota, **params):
        url = f"https://api.the-odds-api.com/v4/{rota}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        req.add_unredirected_header("x-api-key", self.chave)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                gasto = resp.headers.get("x-requests-last", "")
                saldo = resp.headers.get("x-requests-remaining")
                self.creditos += int(gasto) if gasto.isdecimal() else 0
                self.saldo = saldo if saldo is not None else self.saldo
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"The Odds API respondeu HTTP {exc.code}.") from None
        except OSError:
            raise RuntimeError("Não foi possível se conectar à The Odds API.") from None
        except ValueError:
            raise RuntimeError("A The Odds API retornou uma resposta inválida.") from None


def ler_chave():
    chave = os.environ.get("THE_ODDS_API_KEY", "").strip()
    if not chave and (RAIZ / ".env").is_file():
        texto = (RAIZ / ".env").read_text(encoding="utf-8-sig")
        match = re.search(r"^[ \t]*(?:export[ \t]+)?THE_ODDS_API_KEY[ \t]*=[ \t]*(\S+)",
                          texto, re.MULTILINE)
        chave = match.group(1).strip("\"'") if match else ""
    if not chave:
        raise RuntimeError("Configure THE_ODDS_API_KEY no ambiente ou no .env do projeto.")
    return chave


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int, default=3, help="máximo de jogos por execução (1 a 20)")
    parser.add_argument("--banco", type=Path, default=RAIZ / "dados_locais" / "odds.sqlite3")
    args = parser.parse_args()
    if not 1 <= args.limite <= 20:
        parser.error("--limite precisa estar entre 1 e 20")
    os.umask(0o077)
    try:
        api = OddsAPI(ler_chave())
        resumo = coletar(api, args.banco, args.limite)
    except (RuntimeError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"Coleta interrompida: {exc} Capturas anteriores não são apagadas.\n")
    except (TypeError, ValueError, KeyError):
        parser.exit(1, "Coleta interrompida: formato de resposta inesperado.\n")
    print(f"Jogos consultados: {resumo['consultados']} | Casas por jogo: {len(CASAS)}")
    print(f"Capturas: {resumo['registros']} | Com 1X2 e X2: {resumo['completos']} | "
          f"Jogos já iniciados, ignorados: {resumo['ja_iniciados']}")
    if resumo["registros"]:
        print(f"Banco: {args.banco}")
    if api.saldo is not None:
        print(f"Créditos usados: {api.creditos} | Saldo da conta: {api.saldo}")


if __name__ == "__main__":
    main()
