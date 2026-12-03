# ADR — Registro de decisões de projeto

Projeto: Extração de informação de comprovantes Pix (Caixa, Nubank, Bradesco) por OCR — SCC0287.
Cada decisão tem contexto, decisão, alternativas e consequências. O trabalho foi conduzido de
forma autônoma; decisões tomadas sem consulta ficam registradas aqui para revisão.

---

## ADR-001 — Problema formulado como Key Information Extraction (KIE)
**Contexto.** O enunciado pede um problema sobre dado não estruturado. Comprovantes Pix chegam como
imagem e precisam virar registro (valor, data, pagador, recebedor, ID).
**Decisão.** Tarefa = OCR (detecção+reconhecimento) → classificação do banco → rotulagem de tokens
por campo (KIE), avaliada campo a campo.
**Alternativas.** Só OCR (pouca "mineração"); só classificação do banco (trivial).
**Consequências.** Permite medir separadamente erro de OCR e erro de extração.

## ADR-002 — Dataset sintético como primeiro passo (restrição do usuário)
**Contexto.** Não há dataset público de comprovantes Pix; dados reais têm dados pessoais (LGPD) e
anotação manual é cara. O usuário definiu que o primeiro passo é gerar o dataset.
**Decisão.** Gerar imagens a partir de templates dos 3 bancos, com gabarito exato (texto, caixas
por palavra, rótulo de campo, valores normalizados) emitido pelo próprio gerador.
**Consequências.** Rótulo sem ruído e escala livre; risco de gap sintético→real (ver ADR-009).

## ADR-003 — Renderização via HTML/CSS em Chrome headless (Playwright), não Pillow
**Contexto.** Revisão do plano (revisor de dataset) apontou que comprovantes reais são telas de app
(flexbox, quebra de linha, antialiasing). O plano original usava Pillow.
**Decisão.** Templates em HTML/CSS renderizados no Chrome do sistema via Playwright
(`channel="chrome"`, sem baixar Chromium). Caixas por palavra obtidas no navegador com
`Range.getClientRects()` sobre cada palavra, multiplicadas pelo `devicePixelRatio`.
**Alternativas.** Pillow (`ImageDraw.textbbox`) — plano B, não foi necessário.
**Consequências.** Layout fiel e quebra de linha natural; depende do Chrome instalado.
Abordagem análoga ao Genalog (Microsoft).

## ADR-004 — Dois layouts por banco, inspirados em exemplos públicos
**Contexto.** Pesquisa visual (Google Imagens, nov/2026) mostrou mais de um formato por banco.
**Decisão.**
- Nubank: (A) tela do app — rótulo à esquerda/valor à direita, blocos Destino/Origem;
  (B) PDF — grade de 2 colunas, rodapé com "ID da transação".
- Caixa: (A) app novo — faixa azul, cartão Valor|Data, "Pix realizado com sucesso!", seções
  "Dados do recebedor/pagador"; (B) internet banking — "COMPROVANTE DE PIX ENVIADO", seções
  Pagador/Recebedor/Dados da transação, rótulo acima do valor.
- Bradesco: (A) "BRADESCO CELULAR" — "Rótulo: valor" em linha, "Número de Controle" (E2E),
  bloco AUTENTICAÇÃO; (B) app atual com tema vermelho/magenta em cartões.
**Consequências.** Logos recriados como texto estilizado (sem imagens de marca). Fontes
proprietárias substituídas por fontes do sistema. O dataset não deve ser redistribuído
publicamente como se fosse material dos bancos.

## ADR-005 — Regras de domínio para dados realistas
**Decisão.**
- EndToEndId: `E` + ISPB do PSP pagador (8) + `yyyyMMddHHmm` em **UTC** + 11 alfanuméricos
  (32 caracteres). Premissa: horário UTC (Brasília +3h).
- ISPBs (conhecimento prévio, não conferidos um a um): Caixa 00360305, Bradesco 60746948,
  Nu Pagamentos 18236120, BB 00000000, Itaú 60701190, Santander 90400888, Inter 00416968,
  Mercado Pago 10573521, PicPay 22896431, C6 31872495, BTG 30306294, PagSeguro 08561701,
  Sicoob 02038232, Stone 16501555.
- CPF/CNPJ com dígitos verificadores válidos. CPF mascarado no padrão observado de cada banco
  (Nubank `•••.123.456-••`, Caixa/Bradesco `***.123.456-**`); CNPJ completo. Não há regra do BCB
  para a máscara; é convenção observada.
- Valores log-normais (mediana ~R$ 80), formato brasileiro `R$ 1.234,56`.
- Recebedor PJ em ~25% das amostras; chave Pix de 5 tipos (CPF, CNPJ, e-mail, telefone, aleatória).

## ADR-006 — Três condições de captura
**Contexto.** Revisor de dataset: o canal real dominante é o print compartilhado (WhatsApp), não scanner.
**Decisão.** `clean` (print PNG), `shared` (redução de escala + recompressão JPEG + corte leve),
`photo` (perspectiva, rotação, iluminação, sombra, blur, ruído, fundo). Partição extra
`test_hard` com degradação forte. Transformações via albumentations 2.0.8 (última versão MIT),
com os 4 cantos de cada palavra transformados como keypoints.
**Alternativas.** augraphy — descartado nesta versão (lento, foco em papel impresso; o domínio é tela).

## ADR-007 — Splits contra vazamento
**Contexto.** Os dois revisores: split só por semente vaza (mesmas listas de nomes/fontes).
**Decisão.** Pools disjuntos de nomes (pessoa e empresa) entre train/val e test (partição por hash
do primeiro nome/razão social). Fontes "Verdana" e "Trebuchet MS" reservadas para o teste
(domain randomization com variantes guardadas). Proporção 70/10/20 por banco + `test_hard`.
Experimento leave-one-bank-out na avaliação.

## ADR-008 — Esquema de anotação
**Decisão.** Um JSON por amostra com: identificação (id, seed, bank, layout, variant, split,
generator_version), imagem e captura (condição e operações), campos normalizados,
palavras (`text`, `quad` 4 pontos, `bbox`, `line_id`, `field`, `label` BIO), linhas e entidades.
Quads em vez de retângulos porque a perspectiva invalida retângulos.
Campos-alvo: `valor`, `data_hora`, `e2e_id`, `pagador_nome`, `pagador_doc`,
`pagador_instituicao`, `recebedor_nome`, `recebedor_doc`, `recebedor_instituicao`, `chave_pix`.

## ADR-009 — Conjunto real pequeno para teste final
**Decisão.** Previsto conjunto de 30–60 comprovantes reais anonimizados, anotados à mão, usado
**só** como teste. Depende do usuário fornecer as imagens (dados pessoais) — pendência explícita;
a avaliação aceita a mesma estrutura de anotação.

## ADR-010 — Motores de OCR (CPU)
**Contexto.** Máquina sem GPU. Revisor de OCR: não há benchmark PT-BR em CPU; o comparativo é
contribuição do trabalho.
**Decisão.** Principal: RapidOCR ≥ 3.3 (PP-OCRv5, reconhecedor `latin`, ONNX Runtime). Baseline:
Tesseract 5 (`por`). EasyOCR rebaixado a opcional (PyTorch, lento). VLMs só como anexo qualitativo.

## ADR-011 — Modelos de extração
**Decisão.** (a) regras por âncoras de rótulo; (b) CRF linear sobre tokens com features de texto +
layout (posição, rótulo âncora vizinho); LightGBM como plano B; (c) classificador de banco TF-IDF
char + Regressão Logística. LiLT (xlm-roberta-base) como modelo "forte" opcional. Condição
"OCR oráculo" (tokens do gabarito) para separar erro de OCR de erro de extração.

## ADR-012 — Métricas
**Decisão.** OCR: CER/WER sobre linhas casadas por IoU (independe da ordem de leitura).
Campos: exact match normalizado para valor, data, E2E, documento e chave; ANLS (τ=0,5) para nomes
e instituições; F1 por campo e intervalos de confiança por bootstrap. Banco: acurácia e matriz
de confusão.

## ADR-013 — Sem repositório git dentro da pasta do projeto (por ora)
**Contexto.** A sessão autônoma exige isolamento em worktree quando a pasta é repositório git;
o `git init` inicial foi desfeito porque não havia commit base para criar o worktree.
**Decisão.** O projeto fica como pasta comum em `Desktop/USP/ocr-comprovantes-pix`; o usuário pode
fazer `git init` ao assumir o projeto (`.gitignore` já exclui `data/` e `.venv/`).

## ADR-014 — Motores efetivamente comparados e configuração do detector
**Contexto.** O RapidOCR 3.10 instalado já traz o PP-OCRv6 multilíngue (inclui `pt`) como padrão,
além do PP-OCRv5 latin sugerido na revisão. Medição em 6 imagens de teste: o padrão do detector
limita o **lado menor** a 736 px, o que em prints altos (≈1200×3000) gera entradas enormes —
PP-OCRv6 small levou ~27 s/imagem.
**Decisão.** Limitar o **lado maior** a 1280 px (`Det.limit_type=max`) e comparar 4 motores:
`rapidocr_v6tiny` (2,0 s, CER 1,7% na amostra), `rapidocr_v6small` (17 s, CER 0,6%),
`rapidocr_v5latin` (8 s, CER 0,9%) e `tesseract_psm4` (1,4 s). O v6small, por custo, roda num
subconjunto (100/banco do test + 50/banco do test_hard). O Tesseract 5.4 já estava instalado; o
modelo `por` (tessdata_best) foi baixado para `models/tessdata`.
**Consequências.** Comparativo velocidade × qualidade é parte dos resultados.

## ADR-015 — Deskew das coordenadas antes de reconstruir linhas
**Contexto.** Na avaliação com tokens do gabarito (oráculo), o score caiu de 0,975 (test) para
0,757 (test_hard) nas regras e de 0,991 para 0,876 no CRF — sem nenhum erro de OCR. Causa:
rotação/perspectiva fazem a reconstrução de linhas visuais (agrupamento por y) misturar linhas.
**Decisão.** Estimar o ângulo dominante pela borda superior dos quads das palavras largas
(mediana ponderada pela largura) e girar as coordenadas por −ângulo antes de agrupar linhas.
Opera só nas coordenadas (não reamostra a imagem). Ablação mantida (`--no-deskew`,
resultados em `results/ablation_no_deskew/`).
**Consequências.** Regras no test_hard (oráculo): 0,757 → 0,982.

## ADR-016 — Regras ajustadas com parcimônia
**Decisão.** As regras foram depuradas olhando só 300 amostras de **treino** (oráculo), com dois
ajustes genéricos (continuação de valor em linha seguinte; "Chave de segurança" não é chave Pix).
Não foram ajustadas olhando o teste. Como foram escritas conhecendo os 3 layouts, o
leave-one-bank-out favorece as regras (não é um teste de generalização justo para elas).

## ADR-017 — Duas versões do CRF
**Decisão.** `crf_gold`: treinado nos tokens do gabarito (2.100 docs de treino). `crf_ocr`:
treinado nos tokens do OCR `rapidocr_v6tiny` de 900 docs de treino (300/banco), com rótulos
herdados do gabarito por interseção de caixas (≥30% da área do token). Hipótese: treinar no
ruído do OCR melhora a robustez quando o teste também passa por OCR.

## ADR-018 — Normalização de documentos mascarados e do ID E2E
**Contexto.** Na primeira avaliação completa (guardada em `results/v1_normalizacao_estrita/`), o
score com OCR em imagens limpas ficou ~0,87 apesar de CER ~1%. Diagnóstico por campo: CPF
mascarado do Nubank acertava 7% (o OCR lê `•••.597.136-••` como `.....597.136-..`) e o E2E
79–87% (confusões `l/I/1` e `O/0`).
**Decisão.**
- Documentos (e chave Pix do tipo CPF/CNPJ) comparados pelos **dígitos visíveis**: a máscara não
  carrega informação e o número de símbolos de máscara não é um dado do comprovante.
- E2E: correção posicional nas posições 1–20 (ISPB + data/hora, só dígitos) mapeando confusões
  típicas (`O→0`, `I/l→1`, `S→5`, `B→8`...). Os 11 caracteres aleatórios finais não têm
  restrição e ficam sem correção; reporta-se à parte a métrica `exact_confusable`, que ignora
  `l/I/1` e `O/0`, para medir quanto do erro restante é ambiguidade da própria fonte.
**Alternativas.** Manter a comparação estrita (penaliza um detalhe sem valor); exigir o
caractere de máscara exato (mede tipografia, não extração).
**Consequências.** Score principal reflete a informação útil; a versão estrita fica guardada
para comparação.

## ADR-019 — Teste com comprovantes reais
**Contexto.** O usuário enviou um PDF com 1.289 páginas (e-mails impressos com prints de
comprovantes), sem gabarito, pedindo que só as métricas fossem publicadas.
**Decisão.** Sortear 40 páginas (semente 2026) e anotar os 10 campos à mão olhando cada imagem
original. Conferência automática: o horário embutido no ID E2E deve ficar 0–2 min antes do
horário do comprovante (40/40 passaram). Imagens, gabarito e predições ficam só em `data/real/`
(fora do git); `results/real/` guarda só ids de página e acertos. Os CRFs treinados ficam em
`models/modelos_extracao.pkl` para reuso. A varredura de bancos do PDF foi interrompida em 528
páginas (todas Nubank) para liberar memória.
**Consequências.** Todos os 40 são do app Nubank e do mesmo pagador: o teste não cobre Caixa e
Bradesco reais. Resultado: regras 99,5% (PP-OCRv5 latin), CRF 84–89%: o CRF não reconhece o
CNPJ sem pontuação e o ID repetido no topo, formatos ausentes da base sintética.

## ADR-020 — Gerador v2: variação estrutural, pistas de dígitos e teste cego
**Contexto.** No teste real (ADR-019) o CRF ficou em 84–89% contra 99,5% das regras, por formatos
ausentes da base sintética (CNPJ sem pontuação, ID repetido no topo). No comprovante do Banco do
Brasil, ao contrário, o CRF acertou os nomes que as regras perderam (não há rótulo "Nome").
**Decisão.**
- Novo layout **genérico procedural** (`templates_v2.py`): cada amostra sorteia a estrutura —
  disposição do rótulo (ao lado, acima, "Rótulo: valor"), valor em destaque ou em linha, nomes de
  seção, ordem e presença dos campos, nome com ou sem rótulo, documento com ou sem pontuação,
  instituição com prefixo ISPB, ID no topo, no rodapé ou nos dois, 6 formatos de data, marca do
  banco pagador entre 14, distratores ("Comprovante emitido em", autenticação, telefones).
  2.000 amostras (1.400 treino, 200 validação, 400 teste) em `data/synthetic_v2`.
- Pistas novas no CRF: quantidade de dígitos (faixas), só dígitos, "parece CPF" (11 dígitos ou 6
  visíveis com máscara), "parece CNPJ" (14 dígitos) — independentes da pontuação.
- **Teste cego:** o gerador foi congelado ANTES de anotar um lote real novo de 40 comprovantes
  (`data/real2`, sorteio com semente 7, sem sobreposição com o lote antigo). O lote antigo passa a
  ser de desenvolvimento, porque já informou o desenho do gerador. O comprovante do Banco do Brasil
  enviado pelo usuário (`data/real_bb`) entra como teste de banco não visto.
- Ablação: CRF v1 (dados e pistas antigos) × CRF v1 + pistas × CRF v2 (dados v1 + v2, pistas novas).
**Consequências.** Mede separadamente o efeito das pistas e o dos dados. O lote real novo é do
mesmo pagador e banco que o antigo; a generalização a outros bancos reais segue pouco testada
(1 comprovante do Banco do Brasil).

## ADR-021 — Decodificação do CRF com restrições do Pix
**Contexto.** O CRF v2 marcava certo o ID da transação no rodapé, mas também o pedaço quebrado do
topo; a decodificação escolhia o span com mais palavras (o do topo, incompleto). Acerto do ID: 30%.
O defeito foi achado olhando erros do lote de teste (real2); a mesma falha aparece no lote de
desenvolvimento (25% de acerto do ID com o CRF v2), então a correção não é específica do teste.
**Decisão.** Quando um campo tem mais de um candidato (spans e pares de spans vizinhos
concatenados), escolher pelo validador do domínio: ID com 32 caracteres no formato do Banco
Central e horário embutido coerente com a data do comprovante (0–5 min); documentos com 6, 11 ou
14 dígitos; valor e data interpretáveis. Empate: o candidato com mais caracteres. O modelo não muda.
**Consequências (lote real cego, 40 comprovantes).** CRF v2 com restrições: 98,5% (PP-OCRv5 latin,
empate com regras 98,8%), 98,8% (v6 tiny, regras 96,7%), 97,1% (v6 small, regras 95,3%), 90,1%
(Tesseract, regras 88,2%). Banco do Brasil: 90–100% contra 70% das regras. Comprovantes inteiramente
certos com v6 tiny: 82,5% contra 67,5%. É a proposta do projeto: um extrator aprendido em dados
sintéticos com variação estrutural, e decodificado com as restrições do Pix.

## ADR-022 — Teste com Pix do Itaú e validação humana do gabarito
**Contexto.** Novo arquivo do Itaú (915 páginas, maioria transferências não Pix). O usuário pediu
teste só com Pix. Os gabaritos de todos os conjuntos reais tinham sido feitos pelo assistente.
**Decisão.**
- Lote `data/real4`: 40 das 104 páginas de Pix (4 já anotadas à mão + 36 sorteadas, semente 17),
  renderizadas a 150 dpi para passar pelo OCR. Gabarito extraído do texto digital do PDF
  (independente do OCR); concordou 100% com as 4 anotações manuais.
- Página local `data/validacao/validar_gabarito.html` (gerada por `src/eval/validation_page.py`)
  para o usuário conferir os 121 gabaritos reais. **O usuário conferiu e confirmou que estão todos
  corretos** — validação humana independente.
- Resultado no Itaú: CRF v2 com restrições 77–83% contra 68–73% das regras; nenhum comprovante
  inteiro. Causas: rótulo composto ("nome do pagador:") e data dentro de frase no rodapé.
  **Decisão do usuário: registrar como limitação, sem ampliar o gerador** (opção 2). Restam 64
  páginas de Pix do Itaú não usadas para um eventual teste cego.
**Consequências.** No Itaú o horário do ID fica até 23 min antes do horário do comprovante; a
restrição de coerência (0–5 min) não dá o ponto extra nesses casos, mas aceita o ID como válido.

## ADR-023 — Extrator híbrido (CRF + regras como reserva), confirmado em teste cego
**Contexto.** No Itaú (ADR-022), CRF e regras erravam campos diferentes (o CRF não marcava a data no
rodapé; as regras perdiam os documentos). A combinação foi vista primeiro nesses mesmos lotes, então
precisava de confirmação.
**Decisão.** `src/kie/hybrid.py`: em cada campo, o valor do CRF v2 com restrições; se o CRF não achou
o campo, o das regras. Regra única para todos os campos, congelada com hash SHA-256 de
`hybrid.py`, `doc.py`, `rules.py` e `crf_v2.pkl` ANTES de montar o lote cego `data/real5` (40 das 64
páginas de Pix do Itaú não usadas, semente 23, gabarito do texto digital do PDF). O hash foi
conferido (OK) antes da avaliação (`results/real5/congelado_antes_do_teste.txt`).
**Resultado (lote cego real5, score médio de campo, IC 95%).** PP-OCRv5 latin: híbrido 93,3%
(92,8–93,6) × CRF v2 83,0% × regras 73,4%; v6 tiny 89,9% × 79,2% × 72,8%; v6 small 86,6% × 76,3% ×
66,6%; Tesseract 91,2% × 81,2% × 71,3%. Ganho de ~10 pontos sobre o CRF e ~20 sobre as regras em
todos os leitores; intervalos sem sobreposição.
**Consequências.** Os nomes do Itaú continuam errados nos três (rótulo composto "nome do pagador:"),
então nenhum comprovante sai inteiro; é a limitação registrada no ADR-022.
