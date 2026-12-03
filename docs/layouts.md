# Especificação dos layouts sintéticos (etapa E1)

Fonte: pesquisa visual em Google Imagens (nov/2026) por "comprovante pix nubank",
"comprovante pix caixa economica federal app" e "comprovante pix bradesco app". As imagens
públicas foram usadas só como referência de **estrutura** (ordem dos blocos, rótulos, formatos).
Nenhuma imagem, logo ou fonte dos bancos foi copiada: logos são texto estilizado e as fontes
são do sistema (ADR-004).

Implementação: `src/pixgen/templates.py`.

## Nubank

| | A — tela do app (`nubank_app`) | B — PDF (`nubank_pdf`) |
|---|---|---|
| Cabeçalho | "nu" roxo (#820AD1), título "Comprovante de transferência" em 2 linhas | "nu" + "Nubank" à direita, título em 1 linha |
| Data | `03 JUL 2025 - 12:32:10` | idem |
| Corpo | linhas *rótulo à esquerda / valor à direita* | grade de 2 colunas, rótulo pequeno acima do valor |
| Blocos | Valor, Tipo de transferência (Pix), **Destino** (Nome, CPF/CNPJ, Instituição, Chave Pix?, Agência, Conta), **Origem** (Nome, Instituição, Agência, Conta, CPF) | iguais, em grade |
| Rodapé | faixa cinza: "Nu Pagamentos S.A. - Instituição de Pagamento", CNPJ, **ID da transação**, ouvidoria | texto corrido com ID da transação |
| Máscara CPF | `•••.123.456-••` | idem |
| Variações | modo escuro (20%) | — |

## Caixa Econômica Federal

| | A — app (`caixa_app`) | B — internet banking (`caixa_ib`) |
|---|---|---|
| Cabeçalho | barra azul (#005CA9) "Comprovante de Pix enviado" + faixa "CAIXA" | título azul "COMPROVANTE DE PIX ENVIADO" |
| Destaque | cartão com **Valor** e **Data** (data e hora em linhas separadas) | — |
| Status | "Pix realizado com sucesso!" com ícone verde | idem |
| Blocos | Dados do recebedor, Dados do pagador, Dados da transação (ID da transação, Mensagem) | Pagador (Nome, CPF, Conta Origem, Instituição), Recebedor (..., Conta Destino, Chave), Dados da transação (Valor sem "R$", Tarifa, Data/Hora, ID transação, Chave de segurança) |
| Rótulos | rótulo cinza pequeno acima, valor em negrito | `Rótulo:` acima do valor |
| Máscara CPF | `***.123.456-**` | idem |

## Bradesco

| | A — "BRADESCO CELULAR" (`bradesco_celular`) | B — app atual (`bradesco_app`) |
|---|---|---|
| Cabeçalho | URL, "Recomendamos a impressão deste Comprovante", caixa com logo vermelho (#CC092F) + "Comprovante Pix" | gradiente vermelho→magenta, "Comprovante de Pix" / "Pix enviado com sucesso" |
| Formato | `Rótulo: valor` na mesma linha | cartões brancos, rótulo acima |
| Data | `Data e hora: 28/06/2023 20:26:48` | `Sábado, 25/03/2023 às 01:08` (sem segundos) |
| E2E | rótulo **Número de Controle** | **ID da transação** |
| Blocos | Dados de quem pagou, Dados da transação (Valor, Identificador), Dados de quem recebeu | Quem recebeu, Quem pagou, Dados da transação |
| Extras | "Transação concluída pelo BRADESCO CELULAR", bloco AUTENTICAÇÃO (hash, fonte mono) | Código de autenticação |
| Máscara CPF | `***.123.456-**` | idem |

## Distratores presentes de propósito
Agência, conta, "Identificador"/controle (20 dígitos), código de autenticação, chave de
segurança, tarifa, CNPJ da Nu Pagamentos no rodapé, telefones de ouvidoria — textos parecidos com
campos-alvo, mas que não devem ser extraídos.

## Randomização por amostra (`sample_variant`)
Fonte (train: Segoe UI, Arial, Calibri, Tahoma; teste: + Verdana, Trebuchet MS), tamanho de
fonte 13–16 px, espaçamento entre letras, margens, espaçamento entre linhas, largura da tela,
devicePixelRatio (2, 2,5, 3), presença da chave Pix (60%), descrição (30%), modo escuro (Nubank A).
