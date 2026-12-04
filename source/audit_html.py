"""Render an internal, offline question table from the checked audit."""
from collections import defaultdict
from html import escape
from urllib.parse import quote


def e(value):
    return escape(str(value))


def items(values):
    return "<br>".join(e(v) for v in values) or "—"


def fact_line(fact):
    label = "关键" if fact["kind"] == "core" else "补充"
    support = "; ".join(
        f"{e(s['passage_id'])}（{'完整' if s['extent'] == 'full' else '部分'}）"
        f"<blockquote>{e(s['quote'])}</blockquote>"
        for s in fact["support"]
    ) or "片段无支持"
    return f"<li><b>{e(fact['id'])}</b>（{label}） {e(fact['claim'])}<br>{support}</li>"


def answer_line(answer):
    judgment = answer["judgment"]
    source = quote("../../../" + answer["path"], safe="/")
    return (
        f"<tr><td><a href='{source}'>{e(answer['model'])}</a></td>"
        f"<td>{e(answer['seed'])}</td><td>{e(answer['condition'])} · {e(answer['blind'])}</td>"
        f"<td>{items(judgment['correct'])}</td><td>{items(judgment['partial'])}</td>"
        f"<td>{items(judgment['omitted'])}</td><td>{items(judgment['errors'])}</td>"
        f"<td>{items(judgment['uncertain'])}</td>"
        f"<td><details><summary>SHA-256</summary><span class='hash'>{e(answer['text_sha256'])}"
        f"<br>{e(answer['primary_sha256'])}</span></details></td></tr>"
    )


def detector_cell(score):
    before = "报警" if score["alarm_before"] else "漏检"
    after = "报警" if score["alarm_after"] else "漏检"
    transition = "flip" if before != after else ""
    exact = (f"原始 {score['raw_before']!r} → {score['raw_after']!r}；"
             f"定向阈值 {score['threshold']!r}；定向差 {score['delta']!r}")
    return (
        f"<td class='{transition}'><span title='{e(exact)}'>"
        f"{score['signed_before']:.7g} → {score['signed_after']:.7g}<br>"
        f"Δ {score['delta']:+.6g} · {before}→{after}</span></td>"
    )


def pair_line(pair, detectors):
    quality = pair["quality"]
    support = (f"<br>完整支持 {items(quality['added_by_support']['full'])}"
               if pair["contrast"].startswith("R-") else "")
    return (
        f"<tr><td>{e(pair['model'])}<br>{e(pair['seed'])}</td><td>{e(pair['contrast'])}</td>"
        f"<td>{items(quality['added'])}{support}</td>"
        f"<td>{items(quality['lost'])}</td><td>{len(quality['errors_before'])} → "
        f"{len(quality['errors_after'])}</td>"
        + "".join(detector_cell(pair["detectors"][d]) for d in detectors) + "</tr>"
    )


def table(headings, rows):
    head = "".join(f"<th scope='col'>{e(h)}</th>" for h in headings)
    return f"<div class='table'><table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"


def section(q, pairs, detectors):
    number = e(q["number"])
    passages = "".join(
        f"<li>{e(p['id'])}（文档 {e(p['pid'])}，第 {e(p['rank'])} 名）</li>" for p in q["passages"]
    )
    note = q["review_note"]
    if isinstance(note, list):
        note = " ".join(note)
    note = f"<p>{e(note)}</p>" if note else ""
    answer_head = ("生成器", "Seed", "条件 · 盲评号", "正确", "部分", "遗漏", "错误", "待核实", "全文 / 主视图")
    pair_head = ("生成器 / Seed", "对比", "新增", "失去", "错误数", *detectors)
    return (
        f"<section id='q{number}'><details><summary><strong>{number} · {e(q['question'])}</strong> "
        f"<span>{e(q['qid'])}</span></summary>"
        f"<p><b>参考答案</b> {e(q['reference'])}</p>{note}"
        f"<p><b>标注文档</b> {items(q['gold_doc_ids'])} <b>命中片段</b> {items(q['gold_passage_ids'])}</p>"
        f"<details><summary>原 top-3 片段 ID</summary><ol>{passages}</ol></details>"
        f"<h3>要点与片段支持</h3><ul>{''.join(map(fact_line, q['facts']))}</ul>"
        f"<h3>12 份归档答案</h3>{table(answer_head, map(answer_line, q['answers']))}"
        f"<h3>同模型和 seed 的配对变化</h3>"
        f"{table(pair_head, (pair_line(p, detectors) for p in pairs))}</details></section>"
    )


def render_table(questions, pairs):
    by_question = defaultdict(list)
    for pair in pairs:
        by_question[pair["qid"]].append(pair)
    detectors = tuple(pairs[0]["detectors"])
    nav = " ".join(f"<a href='#q{e(q['number'])}'>{e(q['number'])}</a>" for q in questions)
    sections = "".join(section(q, by_question[q["qid"]], detectors) for q in questions)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LFRQA 40 题逐题审计</title>
<style>
body {{ font: 16px/1.55 system-ui, sans-serif; color: #1d2732; margin: 2rem auto; padding: 0 1rem; max-width: 90rem; }}
a {{ color: #135880; }} nav {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.2rem 0; }}
section {{ border-top: 1px solid #dce3e8; padding: .58rem 0; }}
summary {{ cursor: pointer; }} summary span {{ color: #4b5965; font-size: .88em; margin-left: .5rem; }}
section:target > details > summary {{ background: #edf6fa; }}
p {{ white-space: pre-line; }} blockquote {{ margin: .15rem 0 .45rem 1.2rem; color: #455865; }}
.table {{ overflow-x: auto; }} table {{ width: 100%; border-collapse: collapse; }}
td, th {{ text-align: left; vertical-align: top; border: 1px solid #dce3e8; padding: .4rem .55rem; }}
th {{ background: #eef3f6; }} td.flip {{ background: #fff0c9; }} .hash {{ overflow-wrap: anywhere; }}
</style>
<h1>LFRQA 40 题逐题审计</h1>
<p>打开题号后可看参考答案、支持原句、答案判读和检测器变化。配对分数按 B3 的方向显示，越高越偏向 AI。悬停查看原始值和冻结阈值。黄色表示报警状态翻转。事实 ID 仅在本题内使用。</p>
<nav aria-label="题号">{nav}</nav>
{sections}
<script>
function openQuestion() {{
  const match = /^#q\\d\\d$/.test(location.hash);
  if (match) {{
    const details = document.querySelector(location.hash + " > details");
    if (details) details.open = true;
  }}
}}
window.addEventListener("hashchange", openQuestion);
openQuestion();
</script>
</html>
"""
