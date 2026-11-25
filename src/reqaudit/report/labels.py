"""Russian labels for report rendering."""
from reqaudit.models import Criterion, ReadinessVerdict, ReqType, Severity, Source, VerdictStatus

CRITERION = {
    Criterion.NECESSARY: "необходимость",
    Criterion.APPROPRIATE: "уместность",
    Criterion.UNAMBIGUOUS: "однозначность",
    Criterion.COMPLETE: "полнота",
    Criterion.SINGULAR: "единичность",
    Criterion.FEASIBLE: "выполнимость",
    Criterion.VERIFIABLE: "проверяемость",
    Criterion.CORRECT: "корректность",
    Criterion.CONFORMING: "соответствие стандартам",
    Criterion.TRACEABLE: "трассируемость",
    Criterion.SET_COMPLETE: "полнота набора",
    Criterion.SET_CONSISTENT: "согласованность набора",
    Criterion.SET_FEASIBLE: "выполнимость набора",
    Criterion.SET_COMPREHENSIBLE: "понятность набора",
    Criterion.SET_VALIDATABLE: "подтверждаемость набора",
    Criterion.SET_BOUNDED: "ограниченность набора",
}
REQUIREMENT_CRITERIA = [c for c in Criterion if not c.value.startswith("set_")]
SEVERITY = {Severity.CRITICAL: "критичный", Severity.MAJOR: "существенный", Severity.MINOR: "незначительный"}
READINESS = {
    ReadinessVerdict.NOT_READY: "Не готов к разработке",
    ReadinessVerdict.READY_WITH_REMARKS: "Готов к разработке с замечаниями",
    ReadinessVerdict.READY: "Готов к разработке",
    ReadinessVerdict.INCOMPLETE: "Проверка неполная — вердикт не определён",
}
SOURCE = {Source.RULE: "правило", Source.INSPECTOR: "LLM-инспектор", Source.SET_ANALYZER: "LLM-анализ набора"}
STATUS_MARK = {VerdictStatus.OK: "✓", VerdictStatus.VIOLATION: "✗", VerdictStatus.NA: "—"}
REQ_TYPE = {
    ReqType.FUNCTIONAL: "функциональное", ReqType.NONFUNCTIONAL: "нефункциональное", ReqType.DATA: "данные",
    ReqType.INTEGRATION: "интеграция", ReqType.UI: "интерфейс", ReqType.ACCEPTANCE: "критерий приёмки",
    ReqType.API_CONTRACT: "API-контракт", ReqType.GOAL: "цель", ReqType.OTHER: "прочее",
}
