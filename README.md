# OCR de comprovantes Pix

Extração automática dos dados de comprovantes Pix a partir da imagem — valor, data e hora, ID da
transação, pagador, recebedor, documentos, instituições e chave Pix — com um modelo treinado **só
com dados sintéticos** e validado em comprovantes reais.

Projeto final da disciplina SCC0287 — Mineração de Dados Não Estruturados (ICMC-USP).

![Amostras da base sintética](results/figures/dataset_mosaic.png)

## Principais contribuições

1. **Base sintética de comprovantes Pix com gabarito exato.** 5.300 imagens de Caixa, Nubank,
   Bradesco e de um layout genérico procedural, geradas como páginas HTML no Chrome. O texto, a
   caixa e o campo de cada palavra saem do próprio navegador, sem anotação manual. Inclui dados
   falsos coerentes com as regras do Pix (ID da transação no formato do Banco Central, CPF e CNPJ
   válidos) e quatro condições de captura (print, print repassado pelo WhatsApp, foto, foto ruim).
2. **Extrator aprendido com as restrições do Pix.** Um CRF (campo aleatório condicional) rotula
   cada palavra lida pelo OCR; na decodificação, as regras do domínio escolhem entre os
   candidatos (ID de 32 caracteres com o horário coerente com o do comprovante, documentos com
   6, 11 ou 14 dígitos). A proposta final usa as regras escritas à mão só como reserva, quando o
   CRF não acha o campo.
3. **Avaliação honesta em dados reais.** 161 comprovantes reais (Nubank, Itaú e Banco do Brasil)
   com gabarito conferido à mão, testes cegos com o código congelado por hash antes do sorteio, e
   um diagnóstico de onde e por que cada método erra.

## Como foi feito

```
imagem → OCR (PP-OCR, local, sem placa de vídeo) → linhas visuais (com correção de inclinação)
       → CRF rotula cada palavra → restrições do Pix escolhem os candidatos → regras como reserva
       → registro com 10 campos
```

- **Gerador v1:** 6 layouts fixos (2 por banco), reconstruídos a partir de exemplos públicos.
- **Primeiro teste real:** o CRF perdeu para as regras (88,5% × 99,5%) por formatos ausentes da
  base (CNPJ sem pontuação, ID repetido no topo).
- **Gerador v2:** um layout genérico que sorteia a estrutura a cada imagem (disposição dos
  rótulos, ordem e presença dos campos, formatos de documento e data) — o que corrigiu o modelo
  sem escrever regras novas.
- **Comparação de leitores de texto:** RapidOCR (PP-OCRv5 latin, PP-OCRv6 tiny e small) e
  Tesseract 5, todos rodando só no processador.

Cada decisão de projeto está registrada em [`adr.md`](adr.md) (23 decisões, com alternativas e
consequências).

![Gerador genérico](results/figures/dataset_v2_mosaic.png)

## Resultados

Acerto médio por campo, leitor PP-OCRv5 latin (o recomendado):

| Conjunto | Regras | CRF v2 com restrições | **CRF + regras (final)** |
| --- | --- | --- | --- |
| Nubank, teste cego (40 reais) | 98,8% | 98,5% | 98,5% |
| Itaú Pix, teste cego (40 reais) | 73,4% | 83,0% | **93,3%** |
| Banco do Brasil (1 real, banco não visto) | 70% | 90% | 90% |
| Sintético genérico (400) | 63,1% | 87,9% | — |

- O ganho do modelo aparece onde as regras não foram escritas: bancos e layouts novos e leitores
  de texto piores.
- Com o texto perfeito (gabarito), a extração acerta 99,8%: o gargalo é a leitura do texto.
- A versão final foi congelada antes do teste cego do Itaú e ganhou ~10 pontos sobre o CRF e ~20
  sobre as regras, com os 4 leitores.
- Limitação conhecida: no Itaú, rótulos compostos ("nome do pagador:") fazem o rótulo entrar no
  nome, então nenhum comprovante do Itaú sai com os 10 campos certos.

## Como usar

```bash
py -3.12 -m venv .venv
.venv/Scripts/pip install -r requirements.txt
# extrair os dados de uma imagem (Windows/PowerShell)
.\extrair.ps1 "C:\caminho\do\comprovante.jpg"
```

O comando mostra os 10 campos lado a lado pelas regras, pelo CRF e pela combinação final. Os
modelos treinados estão em `models/`. Para regerar a base sintética, rodar o OCR e refazer todas
as avaliações, veja [`docs/REPRODUCAO.md`](docs/REPRODUCAO.md).

## Privacidade

Nenhum comprovante real, gabarito real ou texto lido de comprovante real está neste repositório.
Os resultados com dados reais aparecem apenas como métricas, e a base sintética (só dados falsos)
pode ser regerada pelo gerador.
