import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades"


class IBGEApiError(Exception):
    """Exceção de domínio para falhas de comunicação ou formato na API do IBGE."""


def fetch_json(url: str, timeout: float = 10.0) -> list[dict]:
    """Busca uma URL via HTTP GET e exige retorno no formato list[dict] não vazio.

    Raises:
        IBGEApiError: Em falhas de rede, HTTP, timeout, decodificação ou lista vazia/inválida.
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
    except (http.client.HTTPException, OSError) as err:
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


def _validate_fields(
    items: list[dict], str_keys: tuple[str, ...], context: str
) -> None:
    """Garante que 'id' é int (não bool) e que os campos textuais são str não vazias."""
    for item in items:
        item_id = item.get("id")
        if not isinstance(item_id, int) or isinstance(item_id, bool):
            raise IBGEApiError(
                f"Campo 'id' inválido ou ausente na resposta de {context}."
            )

        for key in str_keys:
            val = item.get(key)
            if not isinstance(val, str) or not val.strip():
                raise IBGEApiError(
                    f"Campo '{key}' inválido ou vazio na resposta de {context}."
                )


def get_estados(timeout: float = 10.0) -> list[dict]:
    """Retorna a lista de estados brasileiros com id, sigla e nome.

    Raises:
        IBGEApiError: Se a API falhar ou retornar registros com campos inválidos.
    """
    url = f"{BASE_URL}/estados"
    raw_estados = fetch_json(url, timeout=timeout)
    _validate_fields(raw_estados, ("sigla", "nome"), "estados")
    return [
        {
            "id": estado["id"],
            "sigla": estado["sigla"].strip(),
            "nome": estado["nome"].strip(),
        }
        for estado in raw_estados
    ]


def get_municipios_por_estado(estado: dict, timeout: float = 10.0) -> list[dict]:
    """Retorna os municípios de um estado a partir do dicionário do estado.

    Raises:
        ValueError: Se o dicionário de estado não contiver 'id' (int) e 'sigla' (str).
        IBGEApiError: Se a API falhar ou retornar registros com campos inválidos.
    """
    estado_id = estado.get("id")
    sigla = estado.get("sigla")
    if (
        not isinstance(estado_id, int)
        or isinstance(estado_id, bool)
        or not isinstance(sigla, str)
        or not sigla.strip()
    ):
        raise ValueError(
            "Dicionário de estado inválido: 'id' (int) e 'sigla' (str) obrigatórios."
        )

    uf_encoded = urllib.parse.quote(sigla.strip(), safe="")
    url = f"{BASE_URL}/estados/{uf_encoded}/municipios"
    raw_municipios = fetch_json(url, timeout=timeout)
    _validate_fields(raw_municipios, ("nome",), f"municípios de {sigla.strip()}")
    return [
        {
            "id": municipio["id"],
            "nome": municipio["nome"].strip(),
            "estado_id": estado_id,
        }
        for municipio in raw_municipios
    ]
