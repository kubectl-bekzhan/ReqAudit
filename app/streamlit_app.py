"""ReqAudit web UI: uv run --group ui streamlit run app/streamlit_app.py"""
from __future__ import annotations

import asyncio
import os
import tempfile
from collections import Counter
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from reqaudit import ingest, pipeline
from reqaudit.answers import write_questions
from reqaudit.fix import apply_fixes, plan_fixes, render_redline
from reqaudit.models import AuditResult, IngestError
from reqaudit.report import labels
from reqaudit.report.jira import write_jira
from reqaudit.report.render import _where, render_html, render_markdown

load_dotenv()
st.set_page_config(page_title="ReqAudit — проверка требований", page_icon="📋", layout="wide")
st.title("ReqAudit — проверка требований")
st.caption("Статическая проверка ТЗ до разработки по ISO/IEC/IEEE 29148 и IEEE 830. Каждая находка подтверждена "
           "цитатой из документа.")

with st.sidebar:
    st.header("Настройки")
    profile = st.radio("Модель", ["dev", "final"], format_func=lambda p: {"dev": "Быстро — claude-haiku-5-5",
                                                                          "final": "Точно — claude-opus-5-5"}[p])
    runs = st.slider("Прогонов (устойчивость находок)", 1, 3, 1,
                     help="Находки сверяются между прогонами, у каждой видна устойчивость k/N. Дольше и дороже.")
    effort_choice = st.selectbox("Effort модели (глубина рассуждений)", ["по профилю", "low", "medium", "high"],
                                 help="Чем выше, тем тщательнее рассуждает Claude, но дольше и дороже.")
    effort = None if effort_choice == "по профилю" else effort_choice
    max_cost = st.number_input("Лимит стоимости, $", min_value=0.0, value=2.0 if profile == "dev" else 8.0, step=0.5)
    if not os.getenv("ANTHROPIC_API_KEY"):
        key = st.text_input("ANTHROPIC_API_KEY", type="password", help="Нужен для проверок моделью")
        if key:
            os.environ["ANTHROPIC_API_KEY"] = key

doc_file = st.file_uploader("Документ требований", type=["pdf", "docx", "md", "txt"])
answers_file = st.file_uploader("Ответы автора на вопросы прошлого ревью (необязательно)", type=["md"])

if st.button("Проверить", type="primary", disabled=doc_file is None):
    work = Path(tempfile.mkdtemp(prefix="reqaudit-"))
    src = work / doc_file.name
    src.write_bytes(doc_file.getvalue())
    ans = None
    if answers_file is not None:
        ans = work / "answers.md"
        ans.write_bytes(answers_file.getvalue())
    with st.status("Проверка документа…", expanded=True) as status:
        result = asyncio.run(pipeline.run(src, profile=profile, runs=runs, ocr=True, max_cost=max_cost or None,
                                          trace_path=work / "trace.jsonl", answers_path=ans, effort=effort,
                                          progress=lambda msg: status.write(msg)))
        status.update(label="Проверка завершена", state="complete", expanded=False)
    st.session_state["result"] = result
    st.session_state["src"] = src
    st.session_state["work"] = work

result: AuditResult | None = st.session_state.get("result")
if result is not None:
    if result.diagnostic:
        st.error(f"{result.diagnostic.message} — {result.diagnostic.hint}")
    else:
        if result.meta.partial_reason:
            st.warning(f"Отчёт неполный: {result.meta.partial_reason}")
        sev = Counter(f.severity.value for f in result.findings)
        cols = st.columns(5)
        cols[0].metric("Вердикт", labels.READINESS[result.readiness] if result.readiness else "—")
        cols[1].metric("Требований", len(result.requirements))
        cols[2].metric("Критичных", sev.get("critical", 0))
        cols[3].metric("Существенных", sev.get("major", 0))
        cols[4].metric("Стоимость", f"${sum(u.cost_usd for u in result.meta.usage):.2f}")

    work: Path = st.session_state["work"]
    md = render_markdown(result)
    tabs = st.tabs(["Отчёт", "Находки", "Вопросы автору", "Исправленное ТЗ", "Файлы"])
    with tabs[0]:
        st.markdown(md)
    with tabs[1]:
        chosen = st.multiselect("Важность", ["critical", "major", "minor"], default=["critical", "major"],
                                format_func=lambda s: labels.SEVERITY[s])
        only_fin = st.checkbox("Только финтех-риски")
        rows = [{"ID": f.fid, "Важность": labels.SEVERITY[f.severity], "Критерий": labels.CRITERION[f.criterion],
                 "Где": _where(f.location), "Цитата": f.quote, "Суть": f.explanation, "Вопрос": f.question,
                 "Исправить": f.suggestion or ""}
                for f in result.findings if f.severity.value in chosen and (not only_fin or f.category == "fintech")]
        st.dataframe(rows, use_container_width=True, hide_index=True)
    questions = write_questions(result, work / "report.questions.md")
    with tabs[2]:
        if questions:
            st.markdown("Ответьте в файле после «Ответ:» и загрузите его выше для второго раунда проверки.")
            st.download_button("Скачать файл вопросов", questions.read_bytes(), "report.questions.md")
            st.markdown(questions.read_text(encoding="utf-8"))
        else:
            st.info("Вопросов нет.")
    fixed_text = red_text = None
    with tabs[3]:
        try:
            doc = ingest.load(st.session_state["src"])
            plan = plan_fixes(doc, result.requirements, result.findings, result.answers)
            fixed_text, red_text = apply_fixes(doc, plan, redline=False), render_redline(doc, plan)
            st.caption(f"Внесено правок: {len(plan.replacements)}; вручную: {len(plan.skipped)}. "
                       "Зачёркнуто — было, жирным — предлагается.")
            st.markdown(red_text)
        except IngestError:
            st.info("Исправленная версия недоступна для этого документа.")
    with tabs[4]:
        st.download_button("Отчёт (Markdown)", md, "report.md")
        st.download_button("Отчёт (HTML)", render_html(result), "report.html")
        st.download_button("Данные (JSON)", result.model_dump_json(indent=2), "report.json")
        jira = write_jira(result, work / "report.jira.csv")
        if jira:
            st.download_button("Задачи для Jira (CSV)", jira.read_bytes(), "report.jira.csv")
        if fixed_text:
            st.download_button("Исправленное ТЗ", fixed_text, "requirements.fixed.md")
            st.download_button("Правки (redline)", red_text, "requirements.redline.md")
