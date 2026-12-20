import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

from coletar_odds import coletar, extrair_captura, salvar


def instante(hora):
    return datetime(2026, 12, 26, hora, tzinfo=timezone.utc)


def jogo():
    return {
        "id": "partida-1",
        "commence_time": "2026-12-26T15:00:00Z",
        "home_team": "Dundee FC",
        "away_team": "St Mirren",
    }


def resposta():
    return {
        **jogo(),
        "bookmakers": [
            {
                "key": "williamhill",
                "markets": [
                    {
                        "key": "h2h",
                        "last_update": "2026-12-26T12:59:00Z",
                        "outcomes": [
                            {"name": "St Mirren", "price": 2.90},
                            {"name": "Dundee FC", "price": 2.25},
                            {"name": "Draw", "price": 3.30},
                        ],
                    },
                    {
                        "key": "double_chance",
                        "last_update": "2026-12-26T12:58:00Z",
                        "outcomes": [
                            {"name": "Dundee FC or Draw", "price": 1.40},
                            {"name": "St Mirren or Draw", "price": 1.60},
                            {"name": "Dundee FC or St Mirren", "price": 1.30},
                        ],
                    },
                ],
            },
            {"key": "virginbet", "markets": []},
            {"key": "unibet_uk", "markets": []},
        ],
    }


class TestColetor(unittest.TestCase):
    def test_seleciona_x2_sem_confundir_com_1x_ou_12(self):
        linhas = extrair_captura(resposta(), instante(13))
        self.assertEqual(set(linhas), {"williamhill", "virginbet", "livescorebet"})
        wh = linhas["williamhill"]
        self.assertEqual((wh["odd_1"], wh["odd_x"], wh["odd_2"], wh["odd_x2"]),
                         (2.25, 3.30, 2.90, 1.60))
        self.assertEqual(wh["h2h_atualizado_utc"], "2026-12-26T12:59:00+00:00")
        self.assertEqual(wh["x2_atualizado_utc"], "2026-12-26T12:58:00+00:00")
        self.assertIsNone(linhas["virginbet"]["odd_x2"])
        self.assertIsNone(linhas["livescorebet"]["odd_1"])

    def test_nao_registra_ao_atingir_o_kickoff(self):
        self.assertEqual(extrair_captura(resposta(), instante(15)), {})

    def test_descarta_preco_invalido_e_mercado_com_hora_futura(self):
        dados = resposta()
        mercados = dados["bookmakers"][0]["markets"]
        mercados[0]["outcomes"][0]["price"] = 1
        mercados[1]["last_update"] = "2026-12-26T13:01:00Z"
        wh = extrair_captura(dados, instante(13))["williamhill"]
        self.assertIsNone(wh["odd_2"])
        self.assertIsNone(wh["odd_x2"])
        self.assertEqual(wh["odd_1"], 2.25)

    def test_historico_preserva_capturas_e_persiste_nulos(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "privado" / "odds.sqlite3"
            salvar(db, extrair_captura(resposta(), instante(13)))
            outra = resposta()
            outra["bookmakers"][0]["markets"][1]["outcomes"][1]["price"] = 1.70
            captura = extrair_captura(outra, instante(14))
            self.assertEqual(salvar(db, captura), (3, 1))
            captura["williamhill"]["odd_x2"] = 2.00
            self.assertEqual(salvar(db, captura), (0, 0))
            with sqlite3.connect(db) as con:
                wh = con.execute(
                    "SELECT odd_x2 FROM capturas WHERE casa='williamhill' ORDER BY capturado_utc"
                ).fetchall()
                self.assertEqual(wh, [(1.60,), (1.70,)])
                self.assertEqual(con.execute("SELECT count(*) FROM capturas").fetchone()[0], 6)
                self.assertEqual(
                    con.execute("SELECT count(*) FROM capturas WHERE odd_x2 IS NULL").fetchone()[0],
                    4,
                )

    def test_limita_coleta_a_jogos_futuros_e_a_tres_casas(self):
        chamadas = []

        def pedir(rota, **params):
            chamadas.append((rota, params))
            if rota.endswith("/events"):
                return [{**jogo(), "id": "decorrido", "commence_time": "2026-12-26T12:00:00Z"},
                        {**jogo(), "id": "outro", "commence_time": "2026-12-26T16:00:00Z"}, jogo()]
            return resposta()

        with tempfile.TemporaryDirectory() as tmp:
            resumo = coletar(pedir, Path(tmp) / "odds.sqlite3", 1, relogio=lambda: instante(13))
        self.assertEqual((resumo["consultados"], resumo["registros"], resumo["completos"]), (1, 3, 1))
        self.assertEqual(chamadas[1][0], "sports/soccer_spl/events/partida-1/odds")
        self.assertEqual(chamadas[1][1]["bookmakers"], "williamhill,virginbet,livescorebet")

    def test_pula_partida_iniciada_sem_consumir_o_limite(self):
        chamadas = []

        def pedir(rota, **params):
            chamadas.append(rota)
            if rota.endswith("/events"):
                return [jogo(),
                        {**jogo(), "id": "segundo", "commence_time": "2026-12-26T16:00:00Z"},
                        {**jogo(), "id": "terceiro", "commence_time": "2026-12-26T18:00:00Z"}]
            if "/terceiro/" in rota:
                return {**resposta(), "id": "terceiro", "commence_time": "2026-12-26T18:00:00Z"}
            if "/segundo/" in rota:
                return {**resposta(), "id": "segundo", "commence_time": "2026-12-26T16:00:00Z"}
            return resposta()

        tempos = iter(map(instante, (13, 13, 14, 16, 16, 16)))
        with tempfile.TemporaryDirectory() as tmp:
            resumo = coletar(pedir, Path(tmp) / "odds.sqlite3", 2, relogio=lambda: next(tempos))
        self.assertEqual(resumo["ja_iniciados"], 1)
        self.assertEqual(resumo["consultados"], 2)
        self.assertTrue(chamadas[2].endswith("/terceiro/odds"))

    def test_timestamp_malformado_nao_descarta_outros_mercados(self):
        dados = resposta()
        dados["bookmakers"][0]["markets"][1]["last_update"] = "sem data"
        stderr = StringIO()
        with redirect_stderr(stderr):
            wh = extrair_captura(dados, instante(13))["williamhill"]
        self.assertIsNone(wh["odd_x2"])
        self.assertEqual(wh["odd_1"], 2.25)
        self.assertIn("mercado descartado", stderr.getvalue())
        self.assertNotIn("sem data", stderr.getvalue())
