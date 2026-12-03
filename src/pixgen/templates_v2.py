"""Layout genérico procedural (gerador v2, ADR-020).

Em vez de um layout fixo, cada amostra sorteia a ESTRUTURA do comprovante: onde fica o valor,
como os rótulos se dispõem (ao lado, acima, "Rótulo: valor"), nomes de seção, ordem e presença dos
campos, formato dos documentos (com ou sem pontuação, mascarado), posição do ID da transação
(topo, rodapé ou ambos), formato da data, prefixo com código do banco na instituição, nome sem o
rótulo "Nome" e distratores (datas de emissão, autenticações, telefones).
"""
from __future__ import annotations

import html
import random

from .fakedata import INSTITUICOES, MESES, DIAS_SEMANA, Transacao, fmt_valor
from .templates import FONTS_TEST_ONLY, FONTS_TRAIN, F

E = html.escape

BRANDS = ["Banco do Brasil", "Itaú", "Banco Inter", "Santander", "C6 Bank", "PicPay", "Mercado Pago",
          "Sicoob", "Nubank", "CAIXA", "Bradesco", "BTG Pactual", "PagBank", "Stone"]
BRAND_OF = {"caixa": "CAIXA", "bradesco": "Bradesco", "nubank": "nu", "bb": "Banco do Brasil", "itau": "Itaú",
            "santander": "Santander", "inter": "inter", "mercadopago": "Mercado Pago", "picpay": "PicPay",
            "c6": "C6 Bank", "btg": "BTG Pactual", "pagseguro": "PagBank", "sicoob": "Sicoob", "stone": "Stone"}
THEMES = [("#820AD1", "#f4f4f4"), ("#005CA9", "#f1f3f6"), ("#CC092F", "#f6f6f6"), ("#003DA5", "#fafafa"),
          ("#EC7000", "#ffffff"), ("#FF7A00", "#f7f7f7"), ("#11C76F", "#ffffff"), ("#00A868", "#f5f5f5"),
          ("#1F1F1F", "#ffffff"), ("#3483FA", "#f5f5f5")]
TITLES = ["Comprovante de transferência", "Comprovante Pix", "Pix enviado", "Comprovante", "Transferência realizada",
          "Comprovante de Pix enviado", "Pix realizado com sucesso"]
REC_TITLES = ["Destino", "Recebedor", "Quem recebeu", "Dados do recebedor", "Para", "Dados de quem recebeu", "Favorecido"]
PAG_TITLES = ["Origem", "Pagador", "Quem pagou", "Dados do pagador", "De", "Dados de quem pagou"]
ID_LABELS = ["ID da transação", "ID", "Identificador", "Código da transação", "ID/Transação", "Número de controle",
             "ID da transação Pix", "E2E ID"]
DOC_LABELS_CPF = ["CPF", "CPF/CNPJ", "Documento"]
DOC_LABELS_CNPJ = ["CNPJ", "CPF/CNPJ", "Documento"]
INST_LABELS = ["Instituição", "Banco", "Instituição financeira", "Instituição"]


def fmt_doc(doc: str, tipo: str, rng: random.Random) -> str:
    """CPF sempre mascarado (estilos variados); CNPJ com pontuação ou só dígitos."""
    if tipo == "cnpj":
        return doc if rng.random() < 0.5 else "".join(c for c in doc if c.isdigit())
    star = rng.choice(["*", "*", "•"])
    mid = doc[3:11]
    if rng.random() < 0.15:  # máscara sem o hífen, como em alguns apps
        return f"{star * 3}{mid}{star * 2}"
    return f"{star * 3}{mid}-{star * 2}"


def fmt_inst(key: str, rng: random.Random) -> str:
    i = INSTITUICOES[key]
    nome = i["nome"] if rng.random() < 0.5 else i["curto"]
    return f"{i['ispb']} {nome}" if rng.random() < 0.25 else nome


def fmt_chave(t: Transacao, rng: random.Random) -> str:
    if t.chave_tipo == "cpf":
        return fmt_doc(t.chave, "cpf", rng)
    if t.chave_tipo == "cnpj":
        return fmt_doc(t.chave, "cnpj", rng)
    if t.chave_tipo == "email" and rng.random() < 0.15:
        return t.chave.rsplit(".", 1)[0] if t.chave.count(".") else t.chave  # e-mail cortado
    return t.chave


def fmt_data(t: Transacao, rng: random.Random):
    dt = t.data_hora
    k = rng.randrange(6)
    if k == 0:
        return f"{dt:%d/%m/%Y} às {dt:%H:%M:%S}", "second"
    if k == 1:
        return f"{dt:%d/%m/%Y} - {dt:%H:%M}", "minute"
    if k == 2:
        return f"{dt.day:02d} {MESES[dt.month - 1]} {dt.year} - {dt:%H:%M:%S}", "second"
    if k == 3:
        return f"{DIAS_SEMANA[dt.weekday()]}, {dt:%d/%m/%Y} {dt:%H:%M}", "minute"
    if k == 4:
        return f"{dt:%d/%m/%Y %H:%M:%S}", "second"
    return f"{dt.day:02d} {MESES[dt.month - 1].capitalize()} {dt.year}, {dt:%H:%M}", "minute"


def sample_variant_v2(rng: random.Random, test_fonts: bool) -> dict:
    fonts = FONTS_TRAIN + (FONTS_TEST_ONLY if test_fonts else [])
    font = rng.choice(fonts)
    if test_fonts and rng.random() < 0.6:
        font = rng.choice(FONTS_TEST_ONLY)
    color, bg = rng.choice(THEMES)
    dark = rng.random() < 0.1
    return {
        "font": font, "fs": rng.randint(13, 16), "ls": round(rng.uniform(-0.2, 0.4), 2), "pad": rng.randint(14, 26),
        "gap": rng.randint(4, 10), "width": rng.randint(340, 440), "dpr": rng.choice([2.0, 2.5, 3.0]),
        "dark": dark, "bg": "#121212" if dark else bg, "fg": "#eeeeee" if dark else "#1f1f1f", "color": color,
        "brand": rng.choice(BRANDS), "title": rng.choice(TITLES),
        "label_style": rng.choices(["lr", "above", "inline"], weights=[5, 4, 2])[0],
        "hero": rng.random() < 0.55, "rec_first": rng.random() < 0.7,
        "rec_title": rng.choice(REC_TITLES), "pag_title": rng.choice(PAG_TITLES),
        "id_pos": rng.choices(["top", "bottom", "both"], weights=[3, 3, 4])[0], "id_label": rng.choice(ID_LABELS),
        "nome_sem_rotulo": rng.random() < 0.3, "show_chave": rng.random() < 0.6,
        "show_conta": rng.random() < 0.5, "show_tipo_conta": rng.random() < 0.3,
        "show_rec_doc": rng.random() < 0.85, "shuffle": rng.random() < 0.4,
        "emitido_em": rng.random() < 0.35, "autenticacao": rng.random() < 0.5,
        "sec_style": rng.choice(["bold", "muted", "caps"]),
    }


def generico(t: Transacao, v: dict, rng: random.Random) -> str:
    v["brand"] = BRAND_OF.get(t.pagador.instituicao, v["brand"])  # marca coerente com o banco pagador
    c, ls = v["color"], v["label_style"]
    muted = "#9a9a9a" if v["dark"] else "#6b6b6b"
    data_txt, prec = fmt_data(t, rng)
    v["date_prec"] = prec

    def row(label, val_html):
        if ls == "lr":
            return f'<div class="lr"><span class="lb">{E(label)}</span><span class="vr">{val_html}</span></div>'
        if ls == "above":
            return f'<div class="ab"><div class="lbs">{E(label)}</div><div class="v">{val_html}</div></div>'
        return f'<div class="il"><span class="lb">{E(label)}:</span> {val_html}</div>'

    def parte(p, papel):
        campos = []
        nome_html = F(f"{papel}_nome", p.nome)
        doc_lab = rng.choice(DOC_LABELS_CPF if p.tipo_doc == "cpf" else DOC_LABELS_CNPJ)
        doc_row = row(doc_lab, F(f"{papel}_doc", fmt_doc(p.doc, p.tipo_doc, rng)))
        inst_row = row(rng.choice(INST_LABELS), F(f"{papel}_instituicao", fmt_inst(p.instituicao, rng)))
        if papel == "recebedor" and not v["show_rec_doc"]:
            doc_row = ""
        campos += [doc_row, inst_row]
        if v["show_conta"]:
            campos += [row("Agência", E(p.agencia)), row("Conta", E(p.conta))]
        if v["show_tipo_conta"]:
            campos.append(row("Tipo de conta", rng.choice(["Conta corrente", "Conta poupança", "Conta de pagamento"])))
        if papel == "recebedor" and v["show_chave"]:
            campos.append(row(rng.choice(["Chave Pix", "Chave"]), F("chave_pix", fmt_chave(t, rng))))
        campos = [x for x in campos if x]
        if v["shuffle"]:
            rng.shuffle(campos)
        if v["nome_sem_rotulo"]:
            head = f'<div class="nm">{nome_html}</div>'
        else:
            head = row("Nome", nome_html)
        titulo = v["rec_title"] if papel == "recebedor" else v["pag_title"]
        return f'<div class="sec"><div class="st">{E(titulo)}</div>{head}{"".join(campos)}</div>'

    valor = F("valor", fmt_valor(t.valor_centavos, rng.choice(["R$ ", "R$ ", "R$"])))
    data = F("data_hora", data_txt)
    id_top = row(v["id_label"], F("e2e_id", t.e2e_id)) if v["id_pos"] in ("top", "both") else ""
    id_bottom = (f'<div class="idb"><div class="lb">{E(v["id_label"])}:</div><div class="mono">{F("e2e_id", t.e2e_id)}</div></div>'
                 if v["id_pos"] in ("bottom", "both") else "")
    if v["hero"]:
        topo = f'<div class="hero">{valor}</div><div class="dt">{data}</div>'
        trans = [row("Tipo de transferência", "Pix")]
    else:
        topo = f'<div class="dt">{data}</div>'
        trans = [row("Valor", valor), row("Tipo de transferência", "Pix")]
    if t.descricao:
        trans.append(row("Descrição", E(t.descricao)))
    if id_top:
        trans.append(id_top)
    partes = [parte(t.recebedor, "recebedor"), parte(t.pagador, "pagador")]
    if not v["rec_first"]:
        partes.reverse()
    extras = []
    if v["emitido_em"]:
        em = t.data_hora.replace(second=min(59, t.data_hora.second + rng.randint(5, 50)))
        extras.append(f"<div>Comprovante emitido em: {em:%d/%m/%Y} às {em:%H:%M:%S}</div>")
    if v["autenticacao"]:
        extras.append(f"<div>Autenticação: {E(t.autenticacao[:24])}</div>")
    extras.append(f"<div>Documento: {E(t.controle[:15])}</div>" if rng.random() < 0.4 else "")
    extras.append(f"<div>SAC: 0800 {rng.randint(100, 999)} {rng.randint(1000, 9999)} · Ouvidoria: 0800 {rng.randint(100, 999)} {rng.randint(1000, 9999)}</div>")
    st_css = {"bold": f"font-weight:700;font-size:{v['fs'] * 1.05:.0f}px",
              "muted": f"color:{muted};font-size:{v['fs'] * 0.9:.0f}px",
              "caps": f"color:{c};font-weight:700;text-transform:uppercase;font-size:{v['fs'] * 0.85:.0f}px"}[v["sec_style"]]
    return f"""<html><head><style>
    *{{box-sizing:border-box;margin:0;padding:0}} html,body{{background:{v['bg']}}}
    body{{font-family:'{v['font']}',sans-serif;font-size:{v['fs']}px;color:{v['fg']};letter-spacing:{v['ls']}px;width:{v['width']}px}}
    .wrap{{padding:{v['pad']}px}} .brand{{color:{c};font-weight:800;font-size:{v['fs'] * 1.4:.0f}px;margin-bottom:10px}}
    h1{{font-size:{v['fs'] * 1.35:.0f}px;font-weight:700;margin-bottom:6px}}
    .hero{{color:{c};font-weight:700;font-size:{v['fs'] * 2:.0f}px;margin:6px 0 2px}} .dt{{color:{muted};margin-bottom:14px}}
    .lr{{display:flex;justify-content:space-between;gap:14px;padding:{v['gap']}px 0}}
    .lr .vr{{text-align:right;max-width:58%;overflow-wrap:anywhere;color:{muted}}} .lb{{font-weight:600}}
    .ab{{padding:{v['gap']}px 0}} .lbs{{color:{muted};font-size:{v['fs'] * 0.85:.0f}px}} .v{{overflow-wrap:anywhere}}
    .il{{padding:{v['gap'] // 2 + 2}px 0;overflow-wrap:anywhere}}
    .sec{{border-top:1px solid #ddd;margin-top:14px;padding-top:10px}} .st{{{st_css};margin-bottom:4px}}
    .nm{{font-weight:600;padding:{v['gap']}px 0}}
    .idb{{margin-top:16px}} .mono{{overflow-wrap:anywhere;font-weight:600}}
    .foot{{margin-top:16px;font-size:{v['fs'] * 0.85:.0f}px;color:{muted};line-height:1.5}}
    </style></head><body><div class="wrap">
    <div class="brand">{E(v['brand'])}</div><h1>{E(v['title'])}</h1>{topo}
    <div class="sec">{''.join(trans)}</div>{''.join(partes)}{id_bottom}
    <div class="foot">{''.join(extras)}</div></div></body></html>"""
