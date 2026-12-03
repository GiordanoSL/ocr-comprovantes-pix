# OCR de comprovantes Pix — Caixa, Nubank e Bradesco (SCC0287)

Extração de informação (KIE) de imagens de comprovantes Pix: OCR → classificação do banco →
rotulagem de campos (valor, data/hora, ID E2E, pagador, recebedor, documentos, instituições,
chave Pix). Primeiro passo: **dataset sintético com gabarito gerado junto**.

- Plano: [`PLANO.md`](PLANO.md) (v1 + revisão v2)
- Decisões de projeto: [`adr.md`](adr.md)
- Layouts reproduzidos: [`docs/layouts.md`](docs/layouts.md)

## Ambiente
```bash
py -3.12 -m venv .venv
.venv/Scripts/pip install playwright Pillow numpy opencv-python-headless "albumentations==2.0.8" \
    faker jiwer rapidfuzz pandas matplotlib scikit-learn "rapidocr>=3.3" onnxruntime pytesseract \
    sklearn-crfsuite seqeval
```
Requisitos externos: Google Chrome instalado (o Playwright usa `channel="chrome"`), Tesseract 5 em
`C:\Program Files\Tesseract-OCR` e `models/tessdata/por.traineddata` (tessdata_best).

## 1. Gerar o dataset sintético
```bash
.venv/Scripts/python -m src.pixgen.generate --out data/synthetic --n-per-bank 1000 --n-hard-per-bank 100 --workers 5
.venv/Scripts/python -m src.pixgen.visualize data/synthetic/test/annotations/<id>.json   # confere o gabarito
.venv/Scripts/python -m src.pixgen.mosaic          # results/figures/dataset_mosaic.png
.venv/Scripts/python -m src.pixgen.export_funsd    # data/funsd (formato tipo FUNSD)
```
Gerado: 3.300 imagens (train 2.100 · val 300 · test 600 · test_hard 300), 6 layouts (2 por banco),
condições `clean` / `shared` / `photo` / `hard`, ~14 min em 5 processos, 841 MB.
Cada amostra tem um JSON com campos normalizados, texto exibido, palavras (quad, bbox, linha,
campo, rótulo BIO), linhas, entidades e as operações de degradação aplicadas.

## 2. OCR (cache em `results/ocr/<motor>/`)
```bash
PYTHONPATH=. bash run_ocr_all.sh     # Tesseract, PP-OCRv6 tiny (teste + 900 de treino), PP-OCRv5 latin, PP-OCRv6 small (subconjunto)
```
O runner pula imagens já processadas, então pode ser retomado.

## 3. Avaliação
```bash
PYTHONPATH=. .venv/Scripts/python -m src.eval.run_eval                     # todos os motores com cache disponível
PYTHONPATH=. .venv/Scripts/python -m src.eval.run_eval --engines oracle --no-deskew --out results/ablation_no_deskew
```
Saídas: `results/metrics.json`, `results/tables/*.csv`, `results/figures/*.png`.

## Resultados

Métrica principal: **score médio de campo** — média dos 10 campos por comprovante; acerto exato
para valor, data/hora, ID E2E, documentos e chave; ANLS (similaridade, limiar 0,5) para nomes e
instituições. IC 95% por bootstrap em `results/tables/extraction_summary.csv`.

![mosaico](results/figures/dataset_mosaic.png)

### Extração (split `test`, 600 imagens; v6 small em 300)

| Fonte dos tokens | Regras | CRF treinado no gabarito | CRF treinado no OCR | Tempo OCR/img |
|---|---|---|---|---|
| Oráculo (gabarito, sem erro de OCR) | 0,997 | 0,998 | 0,996 | — |
| RapidOCR PP-OCRv6 small | 0,951 | 0,952 | **0,968** | ~14–19 s |
| RapidOCR PP-OCRv5 latin | 0,952 | 0,957 | **0,966** | ~11–17 s |
| RapidOCR PP-OCRv6 tiny | 0,899 | 0,891 | 0,930 | ~4–6 s |
| Tesseract 5 (por, psm 4) | 0,716 | 0,712 | 0,765 | ~2–6 s |

No `test_hard` (degradação forte) o melhor arranjo cai para 0,60 (v6 small + CRF OCR).
Tempos medidos com 5 processos em paralelo num i5-1235U (sem GPU).

![heatmap](results/figures/extraction_heatmap.png)

### OCR — erro de caracteres (CER) por condição

| Motor | clean | shared | photo | hard |
|---|---|---|---|---|
| PP-OCRv6 small | 1,2% | 1,1% | 3,0% | 33% |
| PP-OCRv5 latin | 1,1% | 1,2% | 4,0% | 38% |
| PP-OCRv6 tiny | 1,9% | 1,6% | 4,2% | 43% |
| Tesseract 5 | 2,1% | 3,0% | 24,6% | 76% |

![cer](results/figures/ocr_cer_by_condition.png)

### Principais achados
1. **Treinar o CRF no texto do OCR ajuda**: +1 a +5 pontos sobre o CRF treinado no gabarito, em
   todos os motores — o modelo aprende o ruído que vai encontrar.
2. **O gargalo é o OCR, não a extração**: com tokens perfeitos, até as regras chegam a 0,997.
3. **Corrigir a inclinação das coordenadas** antes de montar as linhas levou as regras de 0,757
   para 0,982 no test_hard com tokens perfeitos (`results/ablation_no_deskew/`).
4. **ID E2E**: 80% de acerto exato no melhor motor, 96% se `l/I/1` e `O/0` forem tratados como
   iguais — o erro restante é ambiguidade da fonte nos 11 caracteres aleatórios.
5. **Documentos mascarados**: comparados pelos dígitos visíveis (ADR-018). Na comparação estrita
   o OCR errava a contagem de `•`/`*` (resultado estrito em `results/v1_normalizacao_estrita/`).
6. **Generalização a banco não visto** (leave-one-bank-out, CRF): 0,66 Bradesco · 0,77 Caixa ·
   0,39 Nubank (com OCR v6 tiny). O modelo aprendido depende do layout; as regras ficam em
   0,87–0,95, mas foram escritas conhecendo os três bancos.
7. **Banco emissor**: 95–97% de acerto com RapidOCR (90% com Tesseract), mesmo sem os nomes
   dos bancos no texto.

## Teste com comprovantes reais (40, Nubank, gabarito anotado à mão)
```bash
PYTHONPATH=. .venv/Scripts/python -m src.eval.real_test ocr && PYTHONPATH=. .venv/Scripts/python -m src.eval.real_test predict && PYTHONPATH=. .venv/Scripts/python -m src.eval.real_test score
```

| Leitura | Regras | CRF (OCR) | CRF (gabarito) |
|---|---|---|---|
| PP-OCRv5 latin | **0,995** | 0,885 | 0,842 |
| PP-OCRv6 tiny | 0,975 | 0,891 | 0,778 |
| PP-OCRv6 small | 0,970 | 0,839 | 0,827 |
| Tesseract 5 | 0,898 | 0,772 | 0,740 |

O CRF não reconhece formatos ausentes da base sintética (CNPJ sem pontuação, ID repetido no topo);
as regras generalizam. Métricas em `results/real/`; imagens e gabarito só em `data/real/` (dados pessoais).

## Gerador v2 e CRF com restrições do Pix (ADR-020, ADR-021)
```bash
PYTHONPATH=. .venv/Scripts/python -m src.pixgen.generate --generico --out data/synthetic_v2 --n-per-bank 2000 --n-hard-per-bank 0
PYTHONPATH=. bash run_v2.sh      # OCR do genérico e dos conjuntos reais + comparação (results/v2/)
```
Score médio de campo no lote real **cego** (40 Nubank, anotados depois de congelar o gerador):

| Leitor | Regras | CRF v1 | CRF v2 | CRF v2 + restrições |
|---|---|---|---|---|
| PP-OCRv5 latin | **0,988** | 0,867 | 0,914 | 0,985 |
| PP-OCRv6 tiny | 0,967 | 0,878 | 0,905 | **0,988** |
| PP-OCRv6 small | 0,953 | 0,812 | 0,892 | **0,971** |
| Tesseract 5 | 0,882 | 0,763 | 0,839 | **0,901** |

Banco do Brasil (banco nunca visto, 1 comprovante): regras 0,70; CRF v2 com restrições 0,90–1,00.
Para extrair de uma imagem: `.\extrair.ps1 "C:\caminho\imagem.jpg"`.

## Teste com Pix do Itaú (ADR-022)
```bash
PYTHONPATH=. .venv/Scripts/python -m src.eval.real_test ocr real4 && PYTHONPATH=. .venv/Scripts/python -m src.eval.eval_set real4
```
CRF v2 com restrições 0,77–0,83 contra 0,68–0,73 das regras; limitação registrada: rótulos compostos
("nome do pagador:") e data dentro de frase. Gabaritos reais (121) conferidos pelo usuário com
`python -m src.eval.validation_page` (página local em `data/validacao/`).

## Proposta final: CRF + regras como reserva (ADR-023)
Teste cego com 40 páginas novas de Pix do Itaú, extrator congelado por hash antes do sorteio:
combinação 0,933 × CRF v2 0,830 × regras 0,734 (PP-OCRv5 latin); ~+10 pontos sobre o CRF e ~+20 sobre
as regras com os 4 leitores. `.\extrair.ps1` mostra as três colunas (regras, CRF, combinação).

## Limitações
- Teste real só com 40 comprovantes Nubank de um único pagador (ADR-019).
- O test_hard é deliberadamente extremo; nele o OCR erra 1 em cada 3 caracteres.
- Regras e CRF usam o mesmo vocabulário de rótulos dos três bancos; layouts novos exigem dados novos.

## Pendências
- Acrescentar ao gerador os formatos vistos no real e treinar o CRF de novo; testar Caixa e Bradesco reais.
- Opcional: LiLT (fine-tune em CPU) e VLM como anexo qualitativo.
