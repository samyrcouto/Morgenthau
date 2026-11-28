"""Junta os registros de fontes de cada etapa (pipeline/fontes/*.json) em public/assets/fontes.json.

Cada etapa do pipeline escreve o próprio arquivo de fontes; este script une tudo e avisa
quando duas etapas descrevem a mesma fonte de formas diferentes.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def juntar() -> dict:
    fontes: dict = {}
    arquivos: dict = {}
    for p in sorted((RAIZ / "pipeline" / "fontes").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for k, v in d.get("fontes", {}).items():
            if k in fontes and fontes[k] != v:
                # mantém a primeira e completa campos que faltarem
                for campo, valor in v.items():
                    fontes[k].setdefault(campo, valor)
                print(f"aviso: fonte '{k}' descrita de formas diferentes em {p.name}; mantida a primeira", file=sys.stderr)
            else:
                fontes.setdefault(k, v)
        for k, v in d.get("arquivos", {}).items():
            arquivos[k] = v
    faltando = sorted({f for a in arquivos.values() for f in a.get("fontes", []) if f not in fontes})
    if faltando:
        raise SystemExit(f"fontes citadas sem descrição: {faltando}")
    return {"fontes": fontes, "arquivos": arquivos}


if __name__ == "__main__":
    saida = RAIZ / "public" / "assets" / "fontes.json"
    dados = juntar()
    saida.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(dados['fontes'])} fontes, {len(dados['arquivos'])} arquivos -> {saida}")
