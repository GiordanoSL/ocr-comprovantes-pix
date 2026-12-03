"""Geração de dados falsos coerentes para comprovantes Pix (ADR-005, ADR-007)."""
from __future__ import annotations

import hashlib
import random
import string
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta

from faker import Faker

# ISPB e nomes de exibição por instituição (ADR-005)
INSTITUICOES = {
    "caixa": {"ispb": "00360305", "nome": "CAIXA ECONOMICA FEDERAL", "curto": "CEF"},
    "bradesco": {"ispb": "60746948", "nome": "BANCO BRADESCO S.A.", "curto": "BCO BRADESCO S.A."},
    "nubank": {"ispb": "18236120", "nome": "NU PAGAMENTOS - IP", "curto": "NU PAGAMENTOS S.A."},
    "bb": {"ispb": "00000000", "nome": "BANCO DO BRASIL S.A.", "curto": "BCO DO BRASIL S.A."},
    "itau": {"ispb": "60701190", "nome": "ITAU UNIBANCO S.A.", "curto": "ITAU UNIBANCO S.A."},
    "santander": {"ispb": "90400888", "nome": "BANCO SANTANDER (BRASIL) S.A.", "curto": "BCO SANTANDER (BRASIL) S.A."},
    "inter": {"ispb": "00416968", "nome": "BANCO INTER S.A.", "curto": "BCO INTER S.A."},
    "mercadopago": {"ispb": "10573521", "nome": "MERCADO PAGO IP LTDA.", "curto": "MERCADO PAGO"},
    "picpay": {"ispb": "22896431", "nome": "PICPAY", "curto": "PICPAY BANK - BANCO MULTIPLO S.A"},
    "c6": {"ispb": "31872495", "nome": "BANCO C6 S.A.", "curto": "BCO C6 S.A."},
    "btg": {"ispb": "30306294", "nome": "BANCO BTG PACTUAL S.A.", "curto": "BCO BTG PACTUAL S.A."},
    "pagseguro": {"ispb": "08561701", "nome": "PAGSEGURO INTERNET IP S.A.", "curto": "PAGSEGURO INTERNET S.A."},
    "sicoob": {"ispb": "02038232", "nome": "BANCOOB", "curto": "SICOOB"},
    "stone": {"ispb": "16501555", "nome": "STONE INSTITUICAO DE PAGAMENTO S.A.", "curto": "STONE IP S.A."},
}
BANCOS_ALVO = ("caixa", "nubank", "bradesco")

_fk = Faker("pt_BR")
_fk.seed_instance(0)

_RAMOS = ["Comercio", "Servicos", "Distribuidora", "Alimentos", "Tecnologia", "Transportes",
          "Construcoes", "Consultoria", "Materiais", "Eventos", "Odontologia", "Moveis"]


def _bucket(s: str) -> str:
    """Partição determinística em 'A' (train/val) ou 'B' (test), ~75/25 (ADR-007)."""
    h = int(hashlib.md5(s.encode()).hexdigest(), 16) % 4
    return "B" if h == 0 else "A"


def _build_pools():
    first = sorted({_fk.first_name() for _ in range(4000)})
    last = sorted({_fk.last_name() for _ in range(3000)})
    r = random.Random(0)
    comp = sorted({_fk.last_name() + " " + r.choice(_RAMOS) for _ in range(1500)})
    pools = {"A": {"first": [], "last": last, "company": []},
             "B": {"first": [], "last": last, "company": []}}
    for f in first:
        pools[_bucket(f)]["first"].append(f)
    for c in comp:
        pools[_bucket(c)]["company"].append(c)
    return pools


POOLS = _build_pools()


def gerar_cpf(rng: random.Random) -> str:
    d = [rng.randint(0, 9) for _ in range(9)]
    for n in (10, 11):
        s = sum(v * w for v, w in zip(d, range(n, 1, -1)))
        r = (s * 10) % 11
        d.append(0 if r == 10 else r)
    s = "".join(map(str, d))
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"


def gerar_cnpj(rng: random.Random) -> str:
    d = [rng.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    for w in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        s = sum(v * k for v, k in zip(d, w))
        r = s % 11
        d.append(0 if r < 2 else 11 - r)
    s = "".join(map(str, d))
    return f"{s[:2]}.{s[2:5]}.{s[5:8]}/{s[8:12]}-{s[12:]}"


def mask_doc(doc: str, tipo: str, bank: str) -> str:
    """CPF mascarado pelo padrão observado do banco; CNPJ completo (ADR-005)."""
    if tipo == "cnpj":
        return doc
    star = "•" if bank == "nubank" else "*"
    return f"{star * 3}{doc[3:11]}-{star * 2}"


def _pessoa_nome(rng, pool):
    p = POOLS[pool]
    n = rng.choice(p["first"])
    if rng.random() < 0.3:
        n += " " + rng.choice(p["first"])
    k = rng.choices([1, 2, 3], weights=[3, 5, 2])[0]
    sob = rng.sample(p["last"], k)
    if k >= 2 and rng.random() < 0.35:
        sob.insert(rng.randint(1, len(sob) - 1), rng.choice(["da", "de", "dos", "das"]))
    return " ".join([n] + sob)


def _empresa_nome(rng, pool):
    c = rng.choice(POOLS[pool]["company"])
    return f"{c} {rng.choice(['LTDA', 'ME', 'EIRELI', 'S.A.', 'LTDA ME'])}"


@dataclass
class Parte:
    nome: str
    tipo_doc: str      # cpf | cnpj
    doc: str           # documento completo
    instituicao: str   # chave em INSTITUICOES
    agencia: str
    conta: str


@dataclass
class Transacao:
    bank: str
    valor_centavos: int
    data_hora: datetime  # horário de Brasília
    e2e_id: str
    pagador: Parte
    recebedor: Parte
    chave_tipo: str
    chave: str
    descricao: str | None
    autenticacao: str
    controle: str

    def to_dict(self):
        d = asdict(self)
        d["data_hora"] = self.data_hora.isoformat()
        return d


def _parte(rng, pool, inst, pj_prob):
    pj = rng.random() < pj_prob
    nome = _empresa_nome(rng, pool) if pj else _pessoa_nome(rng, pool)
    if pj or rng.random() < 0.5:
        nome = nome.upper()
    doc = gerar_cnpj(rng) if pj else gerar_cpf(rng)
    ag = "0001" if inst == "nubank" else f"{rng.randint(1, 9999):04d}"
    conta = f"{rng.randint(10000, 99999999)}-{rng.randint(0, 9)}"
    return Parte(nome, "cnpj" if pj else "cpf", doc, inst, ag, conta)


def gerar_e2e(rng, ispb: str, dt_brt: datetime) -> str:
    utc = dt_brt + timedelta(hours=3)
    alfa = string.ascii_letters + string.digits
    return "E" + ispb + utc.strftime("%Y%m%d%H%M") + "".join(rng.choice(alfa) for _ in range(11))


def _chave(rng, rec: Parte):
    if rec.tipo_doc == "cnpj":
        tipo = rng.choice(["cnpj", "email", "aleatoria"])
    else:
        tipo = rng.choices(["cpf", "email", "telefone", "aleatoria"], weights=[3, 3, 2, 2])[0]
    if tipo in ("cpf", "cnpj"):
        return tipo, rec.doc
    if tipo == "email":
        base = "".join(ch for ch in rec.nome.lower().split()[0] if ch.isalpha())
        base = base.encode("ascii", "ignore").decode() or "contato"
        dom = rng.choice(["gmail.com", "hotmail.com", "outlook.com", "yahoo.com.br", "uol.com.br"])
        return tipo, f"{base}{rng.randint(1, 999)}@{dom}"
    if tipo == "telefone":
        return tipo, f"+55{rng.randint(11, 99)}9{rng.randint(10000000, 99999999)}"
    return tipo, str(uuid.UUID(int=rng.getrandbits(128), version=4))


DESCRICOES = ["Aluguel", "Almoço", "Presente", "Pagamento serviço", "Reembolso", "Conta de luz",
              "Mensalidade", "Divisão do jantar", "Frete", "Encomenda", "Material", "Diária"]


def gerar_transacao(rng: random.Random, bank: str, pool: str) -> Transacao:
    valor = max(1, min(int(round(rng.lognormvariate(4.4, 1.3) * 100)), 5_000_000))
    dt = datetime(2022, 1, 1) + timedelta(seconds=rng.randint(0, 4 * 365 * 86400))
    pag = _parte(rng, pool, bank, pj_prob=0.08)
    rec = _parte(rng, pool, rng.choice(list(INSTITUICOES)), pj_prob=0.25)
    ctipo, chave = _chave(rng, rec)
    desc = rng.choice(DESCRICOES) if rng.random() < 0.3 else None
    alfa = string.ascii_uppercase + string.digits
    aut = "".join(rng.choice(alfa) for _ in range(rng.choice([32, 48])))
    controle = "".join(rng.choice(string.digits) for _ in range(20))
    return Transacao(bank, valor, dt, gerar_e2e(rng, INSTITUICOES[bank]["ispb"], dt), pag, rec,
                     ctipo, chave, desc, aut, controle)


def fmt_valor(c: int, prefix: str = "R$ ") -> str:
    reais, cent = divmod(c, 100)
    return prefix + f"{reais:,}".replace(",", ".") + f",{cent:02d}"


MESES = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
DIAS_SEMANA = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira",
               "Sábado", "Domingo"]
