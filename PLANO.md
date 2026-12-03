# Plano — Extração de informação de comprovantes Pix por OCR (SCC0287)

> Versão 1 (abaixo) foi revisada por dois agentes (OCR/KIE e dataset sintético). As mudanças
> adotadas estão na seção 6 e justificadas no `adr.md`.

## 1. Problema e motivação
Comprovantes Pix chegam como imagem (print de app, foto, PDF escaneado) e precisam virar
registro estruturado (quem pagou, quem recebeu, valor, data/hora, ID da transação E2E) para
conciliação financeira, prestação de contas, auditoria de pagamentos. Cada banco tem um layout
próprio e o texto é "não estruturado" do ponto de vista da máquina: é uma imagem.

Tarefa de mineração: **Key Information Extraction (KIE)** sobre documentos visuais =
(a) reconhecimento de texto (OCR: detecção + reconhecimento), (b) classificação do banco
emissor, (c) extração de campos (rotulagem de tokens / entidades com layout).

## 2. Restrição do usuário
O primeiro passo é o **dataset sintético** com gabarito gerado junto, baseado nos modelos
de comprovante Pix de **Caixa Econômica Federal, Nubank e Bradesco**.

## 3. Etapas

### E1 — Pesquisa de layout (referência visual)
- Buscar exemplos públicos dos comprovantes Pix dos 3 bancos (imagens de app / PDF).
- Registrar, por banco: ordem dos blocos, rótulos exatos ("Valor", "Destino", "Quem recebeu"...),
  formato de data ("24 NOV 2026 - 14:32:10" vs "24/11/2026"), cores, tipografia, presença de logo,
  formato do ID (E2E: `E` + ISPB(8) + AAAAMMDDHHMM + 11 alfanum = 32 chars), mascaramento de CPF
  (`***.123.456-**`).
- Saída: `docs/layouts.md` com a especificação de cada template.

### E2 — Gerador de dataset sintético (PRIMEIRO ENTREGÁVEL)
- Python + Pillow, desenhando cada template programaticamente (controle total de bbox).
- Dados falsos coerentes: nomes BR (listas IBGE de nomes/sobrenomes), CPF/CNPJ válidos
  (dígito verificador) e mascarados como cada banco mascara, chaves Pix (CPF, e-mail, telefone,
  aleatória UUID), instituições com ISPB real, valores com distribuição log-normal, datas/horas,
  E2E ID consistente com ISPB do pagador e data/hora.
- Variação intra-template: comprimento de nomes (quebra de linha), campos opcionais (descrição,
  chave ausente), tipo de chave, tema, pequenas variações de fonte/espaçamento.
- Duas "condições de captura":
  - `clean`: print de tela (renderização limpa, PNG)
  - `degraded`: simulação de foto/escaneamento (rotação leve, perspectiva, blur, ruído,
    JPEG, iluminação irregular, baixa resolução).
- Gabarito por amostra (JSON): banco, campos-chave normalizados, texto completo por linha,
  bounding boxes por palavra e por linha com rótulo do campo (formato BIO por token),
  metadados da degradação. Também exportar em formato tipo FUNSD/CORD para reuso.
- Split: train/val/test, com test separado por **semente** e uma partição de test com
  degradação mais forte para medir robustez.
- Tamanho alvo: ~3.000 imagens (1.000 por banco), escalável por CLI.

### E3 — Pipeline OCR (comparativo)
CPU-only (máquina sem GPU). Candidatos:
1. Tesseract 5 (LSTM, `por`) — baseline clássico.
2. RapidOCR (modelos PP-OCR via ONNX Runtime) — detector DB + reconhecedor SVTR/CRNN.
3. EasyOCR (CRAFT + CRNN) — se o tempo de CPU permitir.
Pré-processamento opcional (deskew, binarização adaptativa, upscaling) avaliado como ablação.
Métricas de OCR: CER e WER contra o texto do gabarito (ordenado por linha).

### E4 — Extração de campos
- (a) **Baseline por regras**: identificação do banco por palavras-chave + regex/âncoras de
  rótulo por template (estilo do projeto `Extração comprovante` existente).
- (b) **Modelo aprendido sobre tokens do OCR**: classificação de token (rótulos de campo) com
  features textuais (forma do token, regex, n-gramas de caracteres) + features de layout
  (posição normalizada, rótulo vizinho à esquerda/acima). CRF linear (sklearn-crfsuite) ou
  gradient boosting. Treinado no sintético, rótulos herdados do gabarito por alinhamento
  bbox-OCR ↔ bbox-gabarito (IoU).
- (c) Classificador do banco: TF-IDF de caracteres + Regressão Logística (texto OCR).
- Pós-processamento com validação de domínio: E2E ID regex + checagem de data embutida,
  valor monetário normalizado, data ISO.

### E5 — Avaliação e análise
- Por campo: exact match após normalização, ANLS (similaridade de Levenshtein normalizada),
  F1 micro/macro; por banco; por condição (clean/degraded); por motor de OCR.
- Acurácia do classificador de banco + matriz de confusão.
- Análise de erros: quais campos quebram, efeito da degradação, tempo por imagem.
- Teste de generalização: treinar em 2 bancos e testar no 3º (leave-one-template-out),
  mostrando o limite de modelos ancorados em layout.

### E6 — Entrega
- `README.md` com como reproduzir, `relatorio/` com resultados (tabelas + gráficos),
  `adr.md` com as decisões de projeto, notebook ou script de demonstração.

## 4. Estrutura
```
ocr-comprovantes-pix/
  adr.md  PLANO.md  README.md  requirements.txt
  docs/layouts.md
  src/pixgen/      # gerador sintético (dados falsos, templates, degradação, gabarito)
  src/ocr/         # wrappers dos motores de OCR
  src/kie/         # regras, modelo de tokens, classificador de banco
  src/eval/        # métricas e relatórios
  data/synthetic/  # imagens + gabaritos (gerado, fora do git)
  results/
```

## 5. Riscos
- Fidelidade dos templates → mitigar com referência visual real e variação intra-template.
- Gap sintético→real → declarar como limitação; deixar script pronto para avaliar em um pequeno
  conjunto real anotado manualmente (com dados pessoais anonimizados).
- Sem GPU → priorizar motores ONNX/CPU e modelos leves (CRF), sem fine-tuning de transformers.
- Tesseract não instalado → instalar binário; se impossível, documentar e seguir com RapidOCR.

## 6. Revisão (v2) — mudanças adotadas após a revisão
| Item | v1 | v2 (adotado) | ADR |
|---|---|---|---|
| Renderização | Pillow | HTML/CSS no Chrome headless (Playwright), caixas via `Range.getClientRects()` | 003 |
| Condições de captura | clean / degraded | clean / shared (WhatsApp) / photo + test_hard | 006 |
| Split | por semente | pools de nomes disjuntos + fontes só no teste + leave-one-bank-out | 007 |
| Caixas | retângulos | quads (4 cantos) transformados com a imagem | 008 |
| Conjunto real | mitigação | etapa obrigatória (pendente: depende de imagens do usuário) | 009 |
| OCR | Tesseract, RapidOCR, EasyOCR | RapidOCR PP-OCRv6 tiny/small + PP-OCRv5 latin + Tesseract; EasyOCR fora | 010, 014 |
| Extração | regras + CRF | + condição "OCR oráculo", CRF treinado em OCR, deskew de coordenadas | 011, 015, 017 |
| Métricas | EM / ANLS / F1 | exato p/ valor-data-ID-doc-chave, ANLS p/ nomes, CER por linha casada, IC bootstrap | 012 |
| Opcional | — | LiLT (fine-tune em CPU) e VLM como anexo — não executados nesta rodada | 011 |
