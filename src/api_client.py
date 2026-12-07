import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades"


class IBGEApiError(Exception):
    """Exceção de domínio para falhas de comunicação ou formato na API do IBGE."""


def fetch_json(url: str, timeout: float = 10.0) -> list[dict]:
    """Busca uma URL via HTTP GET e garante retorno no formato list[dict].

    Raises:
        IBGEApiError: Em falhas de rede, HTTP, timeout, decodificação ou formato inesperado.
    """
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            raw_bytes = response.read()
    except urllib.error.HTTPError as err:
        raise IBGEApiError(
            f"Erro HTTP {err.code} ao acessar {url}: {err.reason}"
        ) from err
    except urllib.error.URLError as err:
        if isinstance(err.reason, TimeoutError):
            raise IBGEApiError(
                f"Tempo limite ({timeout}s) excedido ao acessar {url}."
            ) from err
        raise IBGEApiError(f"Falha de conexão ao acessar {url}: {err.reason}") from err
    except (TimeoutError, http.client.IncompleteRead, OSError) as err:
        raise IBGEApiError(
            f"Conexão interrompida durante leitura de {url}: {err}"
        ) from err

    try:
        text = raw_bytes.decode("utf-8")
        data = json.loads(text)
    except UnicodeDecodeError as err:
        raise IBGEApiError(f"Resposta de {url} não está em UTF-8 válido.") from err
    except json.JSONDecodeError as err:
        raise IBGEApiError(
            f"Resposta de {url} não é um JSON válido: {err.msg}"
        ) from err

    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise IBGEApiError(
            f"Formato inesperado em {url}: esperado lista de objetos JSON."
        )

    if not data:
        raise IBGEApiError(f"Nenhum dado retornado pela API em {url}.")

    return data


def _extract_fields(
    items: list[dict], required_keys: tuple[str, ...], context: str
) -> None:
    """Valida que todos os dicionários possuem as chaves obrigatórias."""
    for item in items:
        missing = [k for k in required_keys if k not in item]
        if missing:
            raise IBGEApiError(
                f"Campos ausentes ({', '.join(missing)}) na resposta de {context}."
            )


def get_estados(timeout: float = 10.0) -> list[dict]:
    """Retorna a lista de estados brasileiros com id, sigla e nome."""
    url = f"{BASE_URL}/estados"
    raw_estados = fetch_json(url, timeout=timeout)
    _extract_fields(raw_estados, ("id", "sigla", "nome"), "estados")
    return [
        {
            "id": estado["id"],
            "sigla": estado["sigla"],
            "nome": estado["nome"],
        }
        for estado in raw_estados
    ]


def get_municipios_por_estado(estado: dict, timeout: float = 10.0) -> list[dict]:
    """Retorna os municípios de um estado a partir do dicionário do estado."""
    if "id" not in estado or "sigla" not in estado:
        raise IBGEApiError(
            "Dicionário de estado inválido: chaves 'id' e 'sigla' são obrigatórias."
        )

    uf_encoded = urllib.parse.quote(str(estado["sigla"]), safe="")
    url = f"{BASE_URL}/estados/{uf_encoded}/municipios"
    raw_municipios = fetch_json(url, timeout=timeout)
    _extract_fields(raw_municipios, ("id", "nome"), f"municípios de {estado['sigla']}")
    return [
        {
            "id": municipio["id"],
            "nome": municipio["nome"],
            "estado_id": estado["id"],
        }
        for municipio in raw_municipios
    ]
