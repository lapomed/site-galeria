"""Normalização/validação de valores de célula por tipo de coluna (Fase 2)."""
from datetime import date as date_cls


class CellError(ValueError):
    """Valor inválido para o tipo da coluna."""


def _parse_date(value):
    if not value:
        return None
    try:
        return date_cls.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def normalize_cell(column, request):
    """Lê o valor cru do request e devolve o dict a gravar em ItemValue.value.

    Levanta CellError se o valor for inválido para o tipo da coluna.
    """
    kind = column.kind

    if kind == "people":
        ids = [int(i) for i in request.POST.getlist("value") if str(i).isdigit()]
        return {"v": ids}

    raw = request.POST.get("value", "")

    if kind in ("text", "link"):
        return {"v": str(raw).strip()[:500]}

    if kind == "number":
        s = str(raw).strip()
        if s == "":
            return {"v": None}
        try:
            num = float(s)
        except ValueError:
            raise CellError("número inválido")
        if num == int(num):
            num = int(num)
        return {"v": num}

    if kind == "date":
        s = str(raw).strip()
        if s == "":
            return {"v": None}
        d = _parse_date(s)
        if d is None:
            raise CellError("data inválida")
        return {"v": d.isoformat()}

    if kind == "checkbox":
        return {"v": str(raw).strip().lower() in ("1", "true", "on", "yes")}

    if kind == "dropdown":
        s = str(raw).strip()
        if s == "":
            return {"v": ""}
        opts = {o.get("value") for o in (column.settings or {}).get("options", [])}
        if s not in opts:
            raise CellError("opção inválida")
        return {"v": s}

    raise CellError("tipo de coluna não suportado")
