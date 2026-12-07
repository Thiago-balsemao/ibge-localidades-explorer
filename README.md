# Explorador de Dados do IBGE

Ferramenta de linha de comando (CLI) em Python que consulta estados e municípios na API pública de Localidades do IBGE, persiste os dados de forma relacional e idempotente em SQLite e executa consultas analíticas com exportação para CSV.

## Pré-requisitos

- **Python 3.10 ou superior**
- Apenas biblioteca padrão do Python (`urllib`, `json`, `sqlite3`, `csv`, `pathlib`, `unicodedata`, `http.client`, `contextlib`) — nenhuma dependência externa necessária.

## Como Clonar e Executar

```bash
git clone [https://github.com/Thiago-balsemao/ibge-localidades-explorer.git](https://github.com/Thiago-balsemao/ibge-localidades-explorer.git)
cd ibge-localidades-explorer
python src/main.py