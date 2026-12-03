"""Templates HTML/CSS dos comprovantes Pix (ADR-003, ADR-004).

Cada valor de campo-alvo é envolvido em <span data-f="campo">; o renderizador extrai as caixas
por palavra e herda o campo do ancestral mais próximo com data-f. Logos são texto estilizado.
"""
from __future__ import annotations

import html
import random

from .fakedata import INSTITUICOES, MESES, DIAS_SEMANA, Transacao, fmt_valor, mask_doc

FONTS_TRAIN = ["Segoe UI", "Arial", "Calibri", "Tahoma"]
FONTS_TEST_ONLY = ["Verdana", "Trebuchet MS"]  # ADR-007


def F(field: str, text: str) -> str:
    return f'<span data-f="{field}">{html.escape(text)}</span>'


def E(text: str) -> str:
    return html.escape(text)


def _inst(key: str, rng: random.Random) -> str:
    i = INSTITUICOES[key]
    return i["nome"] if rng.random() < 0.6 else i["curto"]


def _chave_fmt(t: Transacao) -> str:
    """Chave CPF aparece mascarada como o documento; demais tipos completos."""
    if t.chave_tipo == "cpf":
        return mask_doc(t.chave, "cpf", t.bank)
    return t.chave


def _base_css(v: dict) -> str:
    return f"""
    *{{box-sizing:border-box;margin:0;padding:0}}
    html,body{{background:{v['bg']};}}
    body{{font-family:'{v['font']}',sans-serif;font-size:{v['fs']}px;color:{v['fg']};
         letter-spacing:{v['ls']}px;-webkit-font-smoothing:antialiased;width:{v['width']}px}}
    """


# ----------------------------------------------------------------------------- NUBANK
def nubank_app(t: Transacao, v: dict, rng: random.Random) -> str:
    dt = t.data_hora
    data = f"{dt.day:02d} {MESES[dt.month-1]} {dt.year} - {dt:%H:%M:%S}"
    roxo = "#820AD1"
    mut = "#6b6b6b" if not v["dark"] else "#a8a8a8"
    rows = lambda items: "".join(
        f'<div class="row"><span class="l">{E(l)}</span><span class="r">{val}</span></div>' for l, val in items)
    dest = [("Nome", F("recebedor_nome", t.recebedor.nome)),
            ("CPF" if t.recebedor.tipo_doc == "cpf" else "CNPJ",
             F("recebedor_doc", mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, "nubank"))),
            ("Instituição", F("recebedor_instituicao", _inst(t.recebedor.instituicao, rng))),
            ("Agência", E(t.recebedor.agencia)), ("Conta", E(t.recebedor.conta))]
    if v["show_chave"]:
        dest.insert(3, ("Chave Pix", F("chave_pix", _chave_fmt(t))))
    orig = [("Nome", F("pagador_nome", t.pagador.nome)),
            ("Instituição", F("pagador_instituicao", "NU PAGAMENTOS - IP")),
            ("Agência", E(t.pagador.agencia)), ("Conta", E(t.pagador.conta)),
            ("CPF" if t.pagador.tipo_doc == "cpf" else "CNPJ",
             F("pagador_doc", mask_doc(t.pagador.doc, t.pagador.tipo_doc, "nubank")))]
    desc = f'<div class="row"><span class="l">Descrição</span><span class="r">{E(t.descricao)}</span></div>' if t.descricao else ""
    return f"""<html><head><style>{_base_css(v)}
    .wrap{{padding:{v['pad']}px {v['pad']}px 28px}}
    .logo{{font-weight:800;font-size:30px;color:{roxo if not v['dark'] else '#fff'};letter-spacing:-2px;margin:6px 0 18px}}
    h1{{font-size:{v['fs']*1.85:.0f}px;font-weight:700;line-height:1.15;margin-bottom:6px}}
    .date{{color:{mut};font-size:{v['fs']*0.95:.0f}px;margin-bottom:22px}}
    .row{{display:flex;justify-content:space-between;gap:16px;padding:{v['gap']}px 0}}
    .l{{font-weight:600;white-space:nowrap}} .r{{text-align:right;color:{mut}}}
    .sec{{font-weight:700;font-size:{v['fs']*1.1:.0f}px;margin:22px 0 6px}}
    hr{{border:none;border-top:1px solid {'#e2e2e2' if not v['dark'] else '#333'};margin:16px 0}}
    .foot{{background:{'#f2f2f2' if not v['dark'] else '#1c1c1c'};padding:18px {v['pad']}px;font-size:{v['fs']*0.9:.0f}px;line-height:1.45}}
    .foot b{{display:block;margin-top:10px}} .id{{overflow-wrap:anywhere}}
    </style></head><body><div class="wrap">
    <div class="logo">nu</div>
    <h1>Comprovante de<br>transferência</h1>
    <div class="date">{F('data_hora', data)}</div>
    {rows([('Valor', F('valor', fmt_valor(t.valor_centavos))), ('Tipo de transferência', 'Pix')])}
    {desc}
    <hr><div class="sec">Destino</div>{rows(dest)}
    <hr><div class="sec">Origem</div>{rows(orig)}
    </div><div class="foot">
    <div>Nu Pagamentos S.A. - Instituição de Pagamento</div><div>CNPJ 18.236.120/0001-58</div>
    <b>ID da transação:</b><div class="id">{F('e2e_id', t.e2e_id)}</div>
    <p style="margin-top:12px">Estamos aqui para ajudar se você tiver alguma dúvida.</p>
    <p>Ouvidoria: 0800 887 0463, atendimento em dias úteis, das 09h às 18h (horário de São Paulo).</p>
    </div></body></html>"""


def nubank_pdf(t: Transacao, v: dict, rng: random.Random) -> str:
    dt = t.data_hora
    data = f"{dt.day:02d} {MESES[dt.month-1]} {dt.year} - {dt:%H:%M:%S}"
    roxo = "#820AD1"

    def cell(label, val):
        return f'<div class="c"><div class="lb">{E(label)}</div><div class="vl">{val}</div></div>'
    dlab = "CPF" if t.recebedor.tipo_doc == "cpf" else "CNPJ"
    chave = cell("Chave Pix", F("chave_pix", _chave_fmt(t))) if v["show_chave"] else cell(dlab, F("recebedor_doc", mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, "nubank")))
    dest = (cell("Nome", F("recebedor_nome", t.recebedor.nome)) + cell("Conta", E(t.recebedor.conta)) +
            cell("Instituição", F("recebedor_instituicao", _inst(t.recebedor.instituicao, rng))) + chave +
            cell("Agência", E(t.recebedor.agencia)) +
            (cell(dlab, F("recebedor_doc", mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, "nubank"))) if v["show_chave"] else ""))
    plab = "CPF" if t.pagador.tipo_doc == "cpf" else "CNPJ"
    orig = (cell("Nome", F("pagador_nome", t.pagador.nome)) + cell("Conta", E(t.pagador.conta)) +
            cell("Instituição", F("pagador_instituicao", "NU PAGAMENTOS - IP")) +
            cell(plab, F("pagador_doc", mask_doc(t.pagador.doc, t.pagador.tipo_doc, "nubank"))) +
            cell("Agência", E(t.pagador.agencia)))
    return f"""<html><head><style>{_base_css(v)}
    .wrap{{padding:{v['pad']+10}px}} .top{{display:flex;justify-content:space-between;align-items:center}}
    .logo{{font-weight:800;font-size:26px;color:{roxo};letter-spacing:-2px}} .tag{{font-size:{v['fs']*0.8:.0f}px;color:#555}}
    h1{{font-size:{v['fs']*1.3:.0f}px;font-weight:700;margin-top:16px}} .date{{color:#555;font-size:{v['fs']*0.85:.0f}px;margin:2px 0 18px}}
    .g{{display:grid;grid-template-columns:1fr 1fr;column-gap:24px;row-gap:{v['gap']+4}px}}
    .lb{{font-size:{v['fs']*0.8:.0f}px;color:#666}} .vl{{font-size:{v['fs']*0.9:.0f}px;overflow-wrap:anywhere}}
    .sec{{font-weight:700;margin:20px 0 8px;font-size:{v['fs']*0.95:.0f}px}} hr{{border:none;border-top:1px solid #ddd;margin-top:14px}}
    .foot{{margin-top:22px;font-size:{v['fs']*0.78:.0f}px;line-height:1.5;color:#333}}
    </style></head><body><div class="wrap">
    <div class="top"><div class="logo">nu</div><div class="tag">Nubank</div></div>
    <h1>Comprovante de transferência</h1><div class="date">{F('data_hora', data)}</div>
    <div class="g">{cell('Valor', F('valor', fmt_valor(t.valor_centavos)))}{cell('Tipo de transferência', 'Pix')}</div>
    <hr><div class="sec">Destino</div><div class="g">{dest}</div>
    <hr><div class="sec">Origem</div><div class="g">{orig}</div>
    <hr><div class="foot"><div><b>Nu Pagamentos S.A. - Instituição de Pagamento</b></div>
    <div>CNPJ 18.236.120/0001-58</div>
    <div style="margin-top:8px"><b>ID da transação:</b> {F('e2e_id', t.e2e_id)}</div>
    <div style="margin-top:8px">Estamos aqui para ajudar se você tiver alguma dúvida.</div>
    <div>Ouvidoria: 0800 887 0463, atendimento em dias úteis, das 09h às 18h.</div></div>
    </div></body></html>"""


# ----------------------------------------------------------------------------- CAIXA
def caixa_app(t: Transacao, v: dict, rng: random.Random) -> str:
    dt = t.data_hora
    azul = "#005CA9"

    def item(label, val):
        return f'<div class="it"><div class="lb">{E(label)}</div><div class="vl">{val}</div></div>'
    rlab = "CPF" if t.recebedor.tipo_doc == "cpf" else "CNPJ"
    plab = "CPF" if t.pagador.tipo_doc == "cpf" else "CNPJ"
    rec = (item("Nome", F("recebedor_nome", t.recebedor.nome)) +
           item(rlab, F("recebedor_doc", mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, "caixa"))) +
           item("Instituição", F("recebedor_instituicao", _inst(t.recebedor.instituicao, rng))))
    if v["show_chave"]:
        rec += item("Chave Pix", F("chave_pix", _chave_fmt(t)))
    pag = (item("Nome", F("pagador_nome", t.pagador.nome)) +
           item(plab, F("pagador_doc", mask_doc(t.pagador.doc, t.pagador.tipo_doc, "caixa"))) +
           item("Instituição", F("pagador_instituicao", "CAIXA ECONÔMICA FEDERAL")))
    trans = item("ID da transação", F("e2e_id", t.e2e_id))
    if t.descricao:
        trans += item("Mensagem", E(t.descricao))
    return f"""<html><head><style>{_base_css(v)}
    .bar{{background:{azul};color:#fff;padding:14px {v['pad']}px;font-weight:600;font-size:{v['fs']*1.0:.0f}px}}
    .hero{{background:linear-gradient(120deg,#0a6bbd,#1d8fe1);height:70px;padding:16px {v['pad']}px;color:#fff;font-weight:800;font-style:italic;font-size:20px}}
    .card{{background:#fff;margin:-22px {v['pad']}px 0;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.2);display:flex}}
    .card>div{{flex:1;text-align:center;padding:10px 4px}} .card>div+div{{border-left:1px solid #ddd}}
    .k{{color:#777;font-size:{v['fs']*0.85:.0f}px}} .big{{color:{azul};font-weight:700;font-size:{v['fs']*1.25:.0f}px}}
    .small{{color:#555;font-size:{v['fs']*0.8:.0f}px}}
    .ok{{background:#e9f4ea;margin:12px {v['pad']}px;padding:9px 12px;color:{azul};font-weight:600;font-size:{v['fs']*0.9:.0f}px;border-radius:4px}}
    .ok i{{display:inline-block;width:16px;height:16px;border-radius:50%;background:#2e9e3f;vertical-align:-3px;margin-right:8px}}
    .sec{{background:#f1f3f6;margin:10px {v['pad']}px;padding:12px;border-radius:4px}}
    .st{{color:{azul};font-weight:700;border-bottom:1px solid #ccd;padding-bottom:6px;margin-bottom:8px}}
    .it{{margin:{v['gap']}px 0}} .lb{{color:#777;font-size:{v['fs']*0.82:.0f}px}} .vl{{font-weight:700;font-size:{v['fs']*0.95:.0f}px;overflow-wrap:anywhere}}
    </style></head><body>
    <div class="bar">Comprovante de Pix enviado</div><div class="hero">CAIXA</div>
    <div class="card"><div><div class="k">Valor</div><div class="big">{F('valor', fmt_valor(t.valor_centavos))}</div></div>
    <div><div class="k">Data</div><div class="big">{F('data_hora', dt.strftime('%d/%m/%Y'))}</div><div class="small">{F('data_hora', dt.strftime('%H:%M:%S'))}</div></div></div>
    <div class="ok"><i></i>Pix realizado com sucesso!</div>
    <div class="sec"><div class="st">Dados do recebedor</div>{rec}</div>
    <div class="sec"><div class="st">Dados do pagador</div>{pag}</div>
    <div class="sec"><div class="st">Dados da transação</div>{trans}</div>
    <div style="height:16px"></div></body></html>"""


def caixa_ib(t: Transacao, v: dict, rng: random.Random) -> str:
    dt = t.data_hora
    azul = "#0b6fae"

    def item(label, val):
        return f'<div class="it"><div class="lb">{E(label)}:</div><div class="vl">{val}</div></div>'
    rlab = "CPF" if t.recebedor.tipo_doc == "cpf" else "CNPJ"
    plab = "CPF" if t.pagador.tipo_doc == "cpf" else "CNPJ"
    pag = (item("Nome", F("pagador_nome", t.pagador.nome)) +
           item(plab, F("pagador_doc", mask_doc(t.pagador.doc, t.pagador.tipo_doc, "caixa"))) +
           item("Conta Origem", E(f"{t.pagador.agencia} / 1288 / {t.pagador.conta}")) +
           item("Instituição", F("pagador_instituicao", "CAIXA ECONÔMICA FEDERAL")))
    rec = (item("Nome", F("recebedor_nome", t.recebedor.nome)) +
           item(rlab, F("recebedor_doc", mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, "caixa"))) +
           item("Conta Destino", E(f"{t.recebedor.agencia} / {t.recebedor.conta}")) +
           item("Instituição", F("recebedor_instituicao", _inst(t.recebedor.instituicao, rng))))
    if v["show_chave"]:
        rec += item("Chave", F("chave_pix", _chave_fmt(t)))
    trans = (item("Valor", F("valor", fmt_valor(t.valor_centavos, ""))) + item("Tarifa", "0,00") +
             item("Data/Hora", F("data_hora", dt.strftime("%d/%m/%Y %H:%M:%S"))) +
             item("ID transação", F("e2e_id", t.e2e_id)) +
             item("Chave de segurança", E(t.autenticacao[:16])))
    if t.descricao:
        trans += item("Descrição", E(t.descricao))
    return f"""<html><head><style>{_base_css(v)}
    .wrap{{padding:{v['pad']}px}} h1{{color:{azul};font-size:{v['fs']*1.15:.0f}px;font-weight:800;letter-spacing:.5px;margin-bottom:14px}}
    .ok{{display:flex;align-items:center;gap:30px;margin:6px 0 16px;font-size:{v['fs']*0.9:.0f}px}}
    .ok i{{width:24px;height:24px;border-radius:50%;background:#5cb85c}}
    .st{{color:{azul};font-weight:700;font-size:{v['fs']*0.92:.0f}px;margin:14px 0 4px;border-bottom:1px solid #d9d9d9;padding-bottom:4px}}
    .it{{padding:{v['gap']}px 0;border-bottom:1px solid #eee}} .lb,.vl{{font-size:{v['fs']*0.9:.0f}px}} .vl{{overflow-wrap:anywhere}}
    .foot{{margin-top:16px;font-size:{v['fs']*0.75:.0f}px;color:#666}}
    </style></head><body><div class="wrap">
    <h1>COMPROVANTE DE PIX ENVIADO</h1>
    <div class="ok"><i></i><span>Pix realizado com sucesso!</span></div>
    <div class="st">Pagador</div>{pag}<div class="st">Recebedor</div>{rec}
    <div class="st">Dados da transação</div>{trans}
    <div class="foot">SAC CAIXA: 0800 726 0101 · Ouvidoria: 0800 725 7474</div>
    </div></body></html>"""


# ----------------------------------------------------------------------------- BRADESCO
def bradesco_celular(t: Transacao, v: dict, rng: random.Random) -> str:
    dt = t.data_hora
    vermelho = "#CC092F"

    def ln(label, val):
        return f'<div class="ln"><span class="lb">{E(label)}:</span> {val}</div>'
    plab = "CPF" if t.pagador.tipo_doc == "cpf" else "CNPJ"
    dh = dt.strftime("%d/%m/%Y %H:%M:%S")
    aut = t.autenticacao + t.autenticacao[::-1]
    aut_lines = "<br>".join(E(aut[i:i+32]) for i in range(0, len(aut), 32))
    chave = ln("Chave", F("chave_pix", _chave_fmt(t))) if v["show_chave"] else ""
    desc = ln("Descrição", E(t.descricao)) if t.descricao else ""
    return f"""<html><head><style>{_base_css(v)}
    .wrap{{padding:{v['pad']}px}} .url{{font-size:10px;color:#777;margin-bottom:8px}}
    .rec{{text-align:center;font-weight:700;font-size:{v['fs']*0.85:.0f}px}} .rec2{{text-align:center;font-size:{v['fs']*0.75:.0f}px;margin-bottom:10px}}
    .box{{border:1px solid #bbb;padding:12px}}
    .hd{{display:flex;align-items:center;gap:40px;border-bottom:1px solid #ccc;padding-bottom:8px;margin-bottom:10px}}
    .logo{{display:flex;align-items:center;gap:6px;color:{vermelho};font-weight:700;font-size:18px}}
    .logo i{{width:20px;height:20px;background:{vermelho};border-radius:3px}}
    .ttl{{font-weight:700;font-size:{v['fs']*0.9:.0f}px}}
    .ln{{font-size:{v['fs']*0.85:.0f}px;padding:{v['gap']//2}px 0;overflow-wrap:anywhere}} .lb{{color:#333}}
    .st{{font-weight:700;font-size:{v['fs']*0.88:.0f}px;margin-top:12px}}
    .aut{{border:1px solid #bbb;margin-top:12px;padding:8px;text-align:center;font-family:Consolas,monospace;font-size:{v['fs']*0.72:.0f}px}}
    </style></head><body><div class="wrap">
    <div class="url">bi.com.bradesco.mobile/comprovante.pix</div>
    <div class="rec">Recomendamos a impressão deste Comprovante.</div>
    <div class="rec2">Para tanto, utilize a opção de impressão do seu browser.</div>
    <div class="box"><div class="hd"><div class="logo"><i></i>Bradesco</div><div class="ttl">Comprovante Pix</div></div>
    {ln('Data e hora', F('data_hora', dh))}{ln('Número de Controle', F('e2e_id', t.e2e_id))}
    <div class="st">Dados de quem pagou</div>
    {ln('Nome', F('pagador_nome', t.pagador.nome))}{ln(plab, F('pagador_doc', mask_doc(t.pagador.doc, t.pagador.tipo_doc, 'bradesco')))}
    {ln('Instituição', F('pagador_instituicao', 'BANCO BRADESCO S.A.'))}
    <div class="st">Dados da transação</div>
    {ln('Valor', F('valor', fmt_valor(t.valor_centavos)))}{ln('Identificador', E(t.controle))}{desc}
    <div class="st">Dados de quem recebeu</div>
    {ln('Nome', F('recebedor_nome', t.recebedor.nome))}{ln('CPF/CNPJ', F('recebedor_doc', mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, 'bradesco')))}
    {ln('Instituição', F('recebedor_instituicao', _inst(t.recebedor.instituicao, rng)))}{chave}
    <div class="ln" style="margin-top:6px">Transação concluída pelo BRADESCO CELULAR</div>
    <div class="aut"><b>AUTENTICAÇÃO</b><br>{aut_lines}</div></div>
    </div></body></html>"""


def bradesco_app(t: Transacao, v: dict, rng: random.Random) -> str:
    dt = t.data_hora
    dh = f"{DIAS_SEMANA[dt.weekday()]}, {dt:%d/%m/%Y} às {dt:%H:%M}"

    def item(label, val):
        return f'<div class="it"><div class="lb">{E(label)}</div><div class="vl">{val}</div></div>'
    rec = (item("Nome", F("recebedor_nome", t.recebedor.nome)) +
           item("CPF" if t.recebedor.tipo_doc == "cpf" else "CNPJ",
                F("recebedor_doc", mask_doc(t.recebedor.doc, t.recebedor.tipo_doc, "bradesco"))) +
           item("Instituição", F("recebedor_instituicao", _inst(t.recebedor.instituicao, rng))))
    if v["show_chave"]:
        rec += item("Chave Pix", F("chave_pix", _chave_fmt(t)))
    pag = (item("Nome", F("pagador_nome", t.pagador.nome)) +
           item("CPF" if t.pagador.tipo_doc == "cpf" else "CNPJ",
                F("pagador_doc", mask_doc(t.pagador.doc, t.pagador.tipo_doc, "bradesco"))) +
           item("Instituição", F("pagador_instituicao", "BANCO BRADESCO S.A.")) +
           item("Agência | Conta", E(f"{t.pagador.agencia} | {t.pagador.conta}")))
    extra = item("Descrição", E(t.descricao)) if t.descricao else ""
    return f"""<html><head><style>{_base_css(v)}
    .top{{background:linear-gradient(135deg,#CC092F,#A3006E);color:#fff;padding:18px {v['pad']}px 46px}}
    .top .t{{font-weight:600;font-size:{v['fs']*1.05:.0f}px}} .top .s{{opacity:.85;font-size:{v['fs']*0.85:.0f}px;margin-top:4px}}
    .card{{background:#fff;margin:-34px {v['pad']}px 10px;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.15);padding:16px;text-align:center}}
    .card .k{{color:#666;font-size:{v['fs']*0.85:.0f}px}} .card .val{{font-size:{v['fs']*1.7:.0f}px;font-weight:700;color:#222;margin:4px 0}}
    .card .d{{color:#555;font-size:{v['fs']*0.85:.0f}px}}
    .sec{{background:#fff;margin:10px {v['pad']}px;border-radius:12px;padding:14px 16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
    .st{{color:#CC092F;font-weight:700;margin-bottom:6px}} .it{{padding:{v['gap']}px 0;border-bottom:1px solid #f0f0f0}}
    .lb{{color:#777;font-size:{v['fs']*0.8:.0f}px}} .vl{{font-size:{v['fs']*0.95:.0f}px;font-weight:600;overflow-wrap:anywhere}}
    </style></head><body>
    <div class="top"><div class="t">Comprovante de Pix</div><div class="s">Pix enviado com sucesso</div></div>
    <div class="card"><div class="k">Valor</div><div class="val">{F('valor', fmt_valor(t.valor_centavos))}</div>
    <div class="d">{F('data_hora', dh)}</div></div>
    <div class="sec"><div class="st">Quem recebeu</div>{rec}</div>
    <div class="sec"><div class="st">Quem pagou</div>{pag}</div>
    <div class="sec"><div class="st">Dados da transação</div>{item('ID da transação', F('e2e_id', t.e2e_id))}{extra}
    {item('Código de autenticação', E(t.autenticacao[:32]))}</div>
    <div style="height:14px"></div></body></html>"""


TEMPLATES = {
    "nubank": {"A": nubank_app, "B": nubank_pdf},
    "caixa": {"A": caixa_app, "B": caixa_ib},
    "bradesco": {"A": bradesco_celular, "B": bradesco_app},
}

WIDTHS = {("nubank", "A"): (360, 412), ("nubank", "B"): (520, 620), ("caixa", "A"): (360, 412),
          ("caixa", "B"): (380, 460), ("bradesco", "A"): (400, 480), ("bradesco", "B"): (360, 412)}


def sample_variant(rng: random.Random, bank: str, layout: str, test_fonts: bool) -> dict:
    fonts = FONTS_TRAIN + (FONTS_TEST_ONLY if test_fonts else [])
    font = rng.choice(fonts)
    if test_fonts and rng.random() < 0.6:
        font = rng.choice(FONTS_TEST_ONLY)
    dark = bank == "nubank" and layout == "A" and rng.random() < 0.2
    bg = "#111111" if dark else ("#f4f5f7" if (bank, layout) in {("caixa", "A"), ("bradesco", "B")} else "#ffffff")
    w0, w1 = WIDTHS[(bank, layout)]
    return {
        "font": font, "fs": rng.randint(13, 16), "ls": round(rng.uniform(-0.2, 0.4), 2),
        "pad": rng.randint(14, 24), "gap": rng.randint(4, 9), "width": rng.randint(w0, w1),
        "dark": dark, "bg": bg, "fg": "#f0f0f0" if dark else "#1f1f1f",
        "show_chave": rng.random() < 0.6, "dpr": rng.choice([2.0, 2.5, 3.0]),
    }


def render_html(t: Transacao, layout: str, v: dict, rng: random.Random) -> str:
    return TEMPLATES[t.bank][layout](t, v, rng)
