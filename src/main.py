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
    """Busca na API do IBGE apenas os estados selecionados e seus municípios."""
    todos_estados = get_estados()
    estados_selecionados = [
        estado for estado in todos_estados if estado["sigla"] in target_ufs
    ]

    municipios: list[dict] = []
    for estado in estados_selecionados:
        municipios.extend(get_municipios_por_estado(estado))

    return estados_selecionados, municipios


def prompt_search_prefix() -> str | None:
    """Solicita o prefixo de busca ao usuário tratando entrada vazia, Ctrl+C e Ctrl+D."""
    try:
        termo = input("\nDigite o início do nome de um município para buscar: ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nEntrada interrompida pelo usuário. Busca cancelada.")
        return None

    if not termo:
        print("Nenhum termo digitado. Busca ignorada.")
        return None

    return termo


def main() -> None:
    """Ponto de entrada da aplicação CLI."""
    print("Coletando dados da API de Localidades do IBGE (RS, SP, MG)...")

    # ValueError não é capturado intencionalmente: indica violação de contrato interno
    # no código Python e deve expor traceback para diagnóstico durante o desenvolvimento.
    try:
        estados, municipios = fetch_ibge_dataset(TARGET_UFS)
    except IBGEApiError as err:
        print(f"[ERRO DE API] {err}", file=sys.stderr)
        sys.exit(1)

    try:
        with contextlib.closing(get_connection(DB_PATH)) as conn:
            init_tables(conn)
            resumo_gravacao = save_data(conn, estados, municipios)

            print("\n--- Resumo da Persistência ---")
            print(
                f"Estados   -> inseridos: {resumo_gravacao['estados_inseridos']} | "
                f"ignorados: {resumo_gravacao['estados_ignorados']}"
            )
            print(
                f"Municípios -> inseridos: {resumo_gravacao['municipios_inseridos']} | "
                f"ignorados: {resumo_gravacao['municipios_ignorados']}"
            )

            stats = get_municipios_por_estado_stats(conn)
            print("\n--- Total de Municípios por Estado ---")
            for sigla, nome_estado, total in stats:
                print(f"{sigla} ({nome_estado}): {total}")

            lideres = get_estados_lideres(conn)
            print("\n--- Estado(s) com Mais Municípios ---")
            if not lideres:
                print("Nenhum estado encontrado no banco.")
            elif len(lideres) > 1:
                nomes = ", ".join(f"{s} ({n})" for s, n, _ in lideres)
                print(f"Empate registrado ({lideres[0][2]} municípios cada): {nomes}")
            else:
                sigla, nome_estado, total = lideres[0]
                print(f"{sigla} ({nome_estado}) com {total} municípios")

            totais = get_total_registros(conn)
            print("\n--- Total Geral no Banco ---")
            print(f"Estados: {totais['estados']} | Municípios: {totais['municipios']}")

            export_stats_to_csv(stats, CSV_PATH)
            print(f"\nResumo exportado com sucesso para: {CSV_PATH}")

            prefixo = prompt_search_prefix()
            if prefixo is not None:
                encontrados = search_municipios_by_prefix(conn, prefixo)
                print(
                    f"\n--- Resultados da Busca por '{prefixo}' ({len(encontrados)}) ---"
                )
                if not encontrados:
                    print("Nenhum município encontrado com esse prefixo.")
                else:
                    for nome_mun, sigla_uf in encontrados:
                        print(f"- {nome_mun} ({sigla_uf})")

    except StorageError as err:
        print(f"[ERRO DE BANCO/ARQUIVO] {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
