"""Roda o pipeline de dados inteiro, na ordem, e junta as fontes.

Uso (na raiz do repositório):
    /home/user/.venv-morg/bin/python -I pipeline/tudo.py            # tudo
    /home/user/.venv-morg/bin/python -I pipeline/tudo.py relevo_clima gibs  # só algumas etapas

Cada etapa guarda os downloads em .cache/pipeline/<etapa>/ e pode ser rodada de novo sem baixar tudo outra vez.
"""
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ETAPAS = ["natural_earth", "relevo_clima", "gibs", "paises"]  # paises usa o cache do natural_earth


def main(pedidas: list[str]) -> None:
    for etapa in pedidas or ETAPAS:
        if etapa not in ETAPAS:
            raise SystemExit(f"etapa desconhecida: {etapa} (opções: {', '.join(ETAPAS)})")
        print(f"\n=== {etapa} ===", flush=True)
        subprocess.run([sys.executable, "-I", str(RAIZ / f"{etapa}.py")], check=True, cwd=RAIZ.parent)
    print("\n=== fontes ===", flush=True)
    subprocess.run([sys.executable, "-I", str(RAIZ / "juntar_fontes.py")], check=True, cwd=RAIZ.parent)


if __name__ == "__main__":
    main(sys.argv[1:])
