"""Render the archival Planner and Writer fact traces as a local audit table."""
from urllib.parse import quote

from audit_html import e, table


EVIDENCE = {"full": "完整支持", "partial": "部分支持", "none": "无实质支持"}
PLAN = {"correct": "完整列出", "partial": "列出一部分", "incorrect": "写错", "absent": "未列"}
WRITER = {"correct": "完整覆盖", "partial": "部分覆盖", "omitted": "未覆盖"}
PATHS = {
    "plan_carried_through": "规划写明，SR 写入",
    "writer_completed_partial": "SR 补齐不完整规划",
    "writer_corrected_plan": "SR 纠正规划",
    "writer_supplied": "SR 自行补入",
    "writer_not_adopted": "规划写明，SR 未完整采纳",
    "planner_missing": "规划未完整列出",
    "planner_wrong": "规划写错",
}
FIELD = {"target": "目标", "requested_attribute": "所问属性", "answer_points": "答案要点",
         "unresolved": "未解决"}
DETECTION_PATH = "../live_analysis/QUESTION_PAIRS_ZH.html"


def excerpt(text):
    return f"<blockquote>{e(text)}</blockquote>" if text else "<p>未找到对应原句</p>"


def path_to_stage(path):
    return quote("../../../../" + path, safe="/")


def evidence_block(traced):
    rows = []
    for entry in traced["evidence_links"]:
        rows.append(f"<div>第 {entry['rank']} 段 · {e(entry['passage_id'])}{excerpt(entry['quote'])}</div>")
    strength = traced["evidence_status"]
    previous = traced["earlier_evidence_status"]
    previous_label = f"<div>前次题级审计 · {EVIDENCE[previous]}</div>" if strength != previous else ""
    return f"<b>{EVIDENCE[strength]}</b>" + previous_label + "".join(rows)


def plan_block(traced):
    rows = []
    for entry in traced["plan_links"]:
        positions = []
        for ref in entry["locations"]:
            place = FIELD[ref["field"]] + (f" {ref['index']}" if ref["index"] is not None else "")
            source = "、".join(ref["source_ids"])
            positions.append(f"{place}（{source}）" if source else place)
        rows.append(f"<div>{e(' / '.join(positions))}{excerpt(entry['quote'])}</div>")
    return f"<b>{PLAN[traced['plan_status']]}</b>" + "".join(rows)


def draft_cell(event, pair, arm):
    traced = event["trace"]
    status = WRITER[event[f"{arm.lower()}_grade"]]
    if traced["conflicting_arm"] == arm:
        status += " · 有冲突表述"
    path = path_to_stage(pair["stage_paths"][arm])
    quote_text = traced[f"{arm.lower()}_quote"]
    return f"<td><a href='{path}'>{e(status)}</a>{excerpt(quote_text)}</td>"


def event_row(event, pair):
    trace = event["trace"]
    gain = event["direction"] == "gain"
    flag = "新增" if gain else "失去"
    plan_ref = path_to_stage(pair["stage_paths"]["planner"])
    return (
        f"<tr><td>{e(pair['model'])}<br>{e(pair['seed'])}<br>"
        f"<b>{flag} {e(event['fact']['id'])}</b><br>{e(event['fact']['claim'])}</td>"
        f"<td>{evidence_block(trace)}</td>"
        f"<td><a href='{plan_ref}'>Planner 归档</a><br>{plan_block(trace)}</td>"
        f"{draft_cell(event, pair, 'R')}{draft_cell(event, pair, 'SR')}"
        f"<td><b>{PATHS[trace['path']]}</b><br>{e(trace['note'])}</td></tr>"
    )


def question_section(question):
    number = e(question["number"])
    evidence = "".join(f"<li><b>{e(p['id'])}</b>{excerpt(p['text'])}</li>" for p in question["passages"])
    changes = [event_row(event, pair) for pair in question["pairs"] for event in pair["events"]]
    headings = ("生成器 / seed / 关键事实", "原 top-3", "实际 Planner", "R 初稿", "SR 初稿", "追溯判读")
    return (
        f"<section id='q{number}'><details><summary><strong>{number} · {e(question['question'])}</strong> "
        f"<span>{len(changes)} 次变化</span></summary><p><b>参考答案</b> {e(question['reference'])}</p>"
        f"<a href='{DETECTION_PATH}#q{number}'>本题原盲评与检测分数</a>"
        f"<details><summary>三段冻结证据全文</summary><ol>{evidence}</ol></details>"
        f"{table(headings, changes)}</details></section>"
    )


def render(questions, checked):
    nav = " ".join(f"<a href='#q{e(q['number'])}'>{e(q['number'])}</a>" for q in questions)
    sections = "".join(question_section(q) for q in questions)
    gain, loss = (checked["by_direction"][direction]["events"] for direction in ("gain", "loss"))
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SR−R 关键事实逐条追溯</title>
<style>
body {{ font: 16px/1.55 system-ui, sans-serif; color: #1d2732; margin: 2rem auto; padding: 0 1rem; max-width: 96rem; }}
a {{ color: #135880; }} nav {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.2rem 0; }}
section {{ border-top: 1px solid #dce3e8; padding: .58rem 0; }}
summary {{ cursor: pointer; }} summary span {{ color: #4b5965; font-size: .88em; margin-left: .5rem; }}
section:target > details > summary {{ background: #edf6fa; }}
blockquote {{ margin: .28rem 0 .55rem .75rem; color: #455865; overflow-wrap: anywhere; white-space: pre-line; }}
.table {{ overflow-x: auto; }} table {{ width: 100%; border-collapse: collapse; min-width: 65rem; }}
td, th {{ text-align: left; vertical-align: top; border: 1px solid #dce3e8; padding: .4rem .55rem; }}
th {{ background: #eef3f6; }}
</style>
<h1>SR−R 关键事实逐条追溯</h1>
<p>{checked['archived_pairs']} 对归档中有 {checked['pairs_with_changes']} 对发生关键事实变化，涉及 {checked['questions_with_changes']} 题。新增完整覆盖 {gain} 次，失去 {loss} 次。点击题号核对原 top-3、规划字段及两份初稿的原句。标为无实质支持的引文提供相关语境。</p>
<nav aria-label="题号">{nav}</nav>
{sections}
<script>
function openQuestion() {{
  if (/^#q\\d\\d$/.test(location.hash)) {{
    const details = document.querySelector(location.hash + " > details");
    if (details) details.open = true;
  }}
}}
window.addEventListener("hashchange", openQuestion);
openQuestion();
</script>
</html>
"""
