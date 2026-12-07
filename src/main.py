import contextlib
import csv
import sys
from pathlib import Path

from api_client import IBGEApiError, get_estados, get_municipios_por_estado
from database import (
    StorageError,
    get_connection,
    get_estados_lideres,
    get_municipios_por_estado_stats,
    get_total_registros,
    init_tables,
    save_data,
    search_municipios_by_prefix,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "ibge.db"
CSV_PATH = DATA_DIR / "resumo_estados.csv"
TARGET_UFS = ("RS", "SP", "MG")


def export_stats_to_csv(stats: list[tuple[str, str, int]], filepath: Path) -> None:
    """Exporta a contagem de municípios por estado para arquivo CSV UTF-8."""
    try:
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, mode="w", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(["sigla", "estado", "total_municipios"])
            writer.writerows(stats)
    except OSError as err:
        raise StorageError(
            f"Falha ao exportar arquivo CSV '{filepath}': {err}"
        ) from err


def fetch_ibge_dataset(target_ufs: tuple[str, ...]) -> tuple[list[dict], list[dict]]:
    """Busca na API do IBGE os estados alvo e todos os seus municípios."""
    todos_estados = get_estados()
    estados_selecionados = [
        estado for estado in todos_estados if estado["sigla"] in target_ufs
    ]

    encontradas = {estado["sigla"] for estado in estados_selecionados}
    faltantes = sorted(set(target_ufs) - encontradas)
    if faltantes:
        raise IBGEApiError(
            f"Estados não encontrados na resposta da API do IBGE: {', '.join(faltantes)}."
        )

    municipios: list[dict] = []
    for estado in estados_selecionados:
        municipios.extend(get_municipios_por_estado(estado))

    return estados_selecionados, municipios


def prompt_search_prefix() -> str | None:
    """Solicita o prefixo de busca ao usuário tratando entrada vazia e EOF."""
    try:
        termo = input("\nDigite o início do nome de um município para buscar: ").strip()
    except EOFError:
        print("\nEntrada encerrada (EOF). Busca cancelada.")
        return None

    if not termo:
        print("Nenhum termo digitado. Busca ignorada.")
        return None

    return termo


def print_report(
    resumo_gravacao: dict[str, int],
    stats: list[tuple[str, str, int]],
    lideres: list[tuple[str, str, int]],
    totais: dict[str, int],
) -> None:
    """Exibe no terminal o resumo da persistência e das consultas analíticas."""
    print("\n--- Resumo da Persistência ---")
    print(
        f"Estados    -> inseridos: {resumo_gravacao['estados_inseridos']} | "
        f"ignorados: {resumo_gravacao['estados_ignorados']}"
    )
    print(
        f"Municípios -> inseridos: {resumo_gravacao['municipios_inseridos']} | "
        f"ignorados: {resumo_gravacao['municipios_ignorados']}"
    )

    print("\n--- Total de Municípios por Estado ---")
    for sigla, nome_estado, total in stats:
        print(f"{sigla} ({nome_estado}): {total}")

    print("\n--- Estado(s) com Mais Municípios ---")
    if not lideres:
        print("Nenhum estado encontrado no banco.")
    elif len(lideres) > 1:
        nomes = ", ".join(f"{s} ({n})" for s, n, _ in lideres)
        print(f"Empate registrado ({lideres[0][2]} municípios cada): {nomes}")
    else:
        sigla, nome_estado, total = lideres[0]
        print(f"{sigla} ({nome_estado}) com {total} municípios")

    print("\n--- Total Geral no Banco ---")
    print(f"Estados: {totais['estados']} | Municípios: {totais['municipios']}")


def run() -> None:
    """Executa o pipeline completo de coleta, persistência, relatório e busca."""
    print("Coletando dados da API de Localidades do IBGE (RS, SP, MG)...")

    # ValueError não é capturado intencionalmente: indica bug de contrato interno
    # no código Python e deve expor traceback para diagnóstico.
    estados, municipios = fetch_ibge_dataset(TARGET_UFS)

    with contextlib.closing(get_connection(DB_PATH)) as conn:
        init_tables(conn)
        resumo_gravacao = save_data(conn, estados, municipios)
        stats = get_municipios_por_estado_stats(conn)
        lideres = get_estados_lideres(conn)
        totais = get_total_registros(conn)

    print_report(resumo_gravacao, stats, lideres, totais)
    export_stats_to_csv(stats, CSV_PATH)
    print(f"\nResumo exportado com sucesso para: {CSV_PATH.relative_to(BASE_DIR)}")

    prefixo = prompt_search_prefix()
    if prefixo is not None:
        with contextlib.closing(get_connection(DB_PATH)) as conn:
            encontrados = search_municipios_by_prefix(conn, prefixo)
        print(f"\n--- Resultados da Busca por '{prefixo}' ({len(encontrados)}) ---")
        if not encontrados:
            print("Nenhum município encontrado com esse prefixo.")
        else:
            for nome_mun, sigla_uf in encontrados:
                print(f"- {nome_mun} ({sigla_uf})")


def main() -> None:
    """Ponto de entrada CLI com tratamento centralizado de falhas."""
    try:
        run()
    except IBGEApiError as err:
        print(f"[ERRO DE API] {err}", file=sys.stderr)
        sys.exit(1)
    except StorageError as err:
        print(f"[ERRO DE BANCO/ARQUIVO] {err}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nExecução interrompida pelo usuário (Ctrl+C).", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
