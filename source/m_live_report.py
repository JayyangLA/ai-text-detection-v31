"""Render the verified M comparisons as a standalone local question table."""
import argparse
from collections import defaultdict
from urllib.parse import quote

from audit_html import detector_cell, e, items, table
from controls import RESULTS, read_json, require


OUTPUT = RESULTS / "m_live"
DETECTOR_LABELS = {
    "fast_gpt2": "Fast-GPT2", "desklib": "Desklib", "roberta": "RoBERTa",
    "superannotate": "SuperAnnotate", "radar": "RADAR", "mage": "MAGE",
}
ARM_LABELS = {"empty_feedback": "空反馈", "feedback": "保留建议"}
BATCH_LABELS = {"canonical": "首批同期", "canonical+recovery": "跨日补齐", "recovery": "两臂同次补发"}


def facts(q):
    entries = []
    for fact in q["facts"]:
        label = "关键" if fact["kind"] == "core" else "补充"
        entries.append(f"<li><b>{e(fact['id'])}</b>（{label}） {e(fact['claim'])}</li>")
    return "".join(entries)


def answer_line(row):
    judgment = row["judgment"]
    link = quote("../../../" + row["stage_path"], safe="/")
    return (
        f"<tr><td>{e(row['model'])}<br>{e(row['seed'])}</td>"
        f"<td>{ARM_LABELS[row['arm']]} · {e(row['label'])}</td>"
        f"<td>{items(judgment['correct'])}</td><td>{items(judgment['partial'])}</td>"
        f"<td>{items(judgment['omitted'])}</td><td>{items(judgment['errors'])}</td>"
        f"<td>{items(judgment['uncertain'])}</td>"
        f"<td><details><summary>查看正文</summary><p>{e(row['text'])}</p>"
        f"<a href='{link}'>生成记录</a></details></td></tr>"
    )


def pair_line(row):
    quality = row["quality"]
    batch = row["submission_batch"]
    return (
        f"<tr><td>{e(row['model'])}<br>{e(row['seed'])}</td>"
        f"<td>{e(BATCH_LABELS.get(batch, batch))}</td>"
        f"<td>{row['accepted_issue_count']}</td>"
        f"<td>{items(quality['added'])}</td><td>{items(quality['lost'])}</td>"
        f"<td>{len(quality['errors_before'])} → {len(quality['errors_after'])}</td>"
        + "".join(detector_cell(row["detectors"][d]) for d in DETECTOR_LABELS) + "</tr>"
    )


def section(q, answers, pairs):
    number = e(q["number"])
    answer_head = ("生成器 / seed", "修订臂 · 盲评号", "正确", "部分", "遗漏", "错误", "待核实", "正文")
    pair_head = ("生成器 / seed", "生成批次", "建议数", "新增", "失去", "错误数", *DETECTOR_LABELS.values())
    note = q.get("note") or ""
    if isinstance(note, list):
        note = " ".join(note)
    return (
        f"<section id='q{number}'><details><summary><strong>{number} · {e(q['question'])}</strong>"
        f" <span>{e(q['qid'])} · {len(pairs)} 对</span></summary>"
        f"<p><b>参考答案</b> {e(q['reference'])}</p><p>{e(note)}</p><ul>{facts(q)}</ul>"
        f"<h3>空反馈 → 保留建议</h3>{table(pair_head, map(pair_line, pairs))}"
        f"<h3>盲评与答案</h3>{table(answer_head, map(answer_line, answers))}</details></section>"
    )


def render(result):
    by_answers, by_pairs = defaultdict(list), defaultdict(list)
    for row in result["answers"]:
        by_answers[row["number"]].append(row)
    for row in result["pairs"]:
        by_pairs[row["number"]].append(row)
    qids = {q["number"] for q in result["questions"]}
    require(set(by_answers) == set(by_pairs) == qids, "Missing question data")
    require(all(len(by_answers[n]) == 2 * len(by_pairs[n]) for n in qids), "Incomplete answer table")
    nav = " ".join(f"<a href='#q{e(q['number'])}'>{e(q['number'])}</a>" for q in result["questions"])
    sections = "".join(section(q, by_answers[q["number"]], by_pairs[q["number"]]) for q in result["questions"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>M 空反馈对照逐题表</title>
<style>
body {{ font: 16px/1.55 system-ui, sans-serif; color: #1d2732; margin: 2rem auto; padding: 0 1rem; max-width: 90rem; }}
a {{ color: #135880; }} nav {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.2rem 0; }}
section {{ border-top: 1px solid #dce3e8; padding: .58rem 0; }}
summary {{ cursor: pointer; }} summary span {{ color: #4b5965; font-size: .88em; margin-left: .5rem; }}
section:target > details > summary {{ background: #edf6fa; }}
p {{ white-space: pre-line; }} .table {{ overflow-x: auto; }} table {{ width: 100%; border-collapse: collapse; }}
td, th {{ text-align: left; vertical-align: top; border: 1px solid #dce3e8; padding: .4rem .55rem; }}
th {{ background: #eef3f6; }} td.flip {{ background: #fff0c9; }}
</style>
<h1>M 空反馈对照逐题表</h1>
<p>展开题号可查原要点、两臂的事实增删和错误、六个检测器的分数和报警。Δ 是保留建议减去空反馈。分数越高越偏向 AI，悬停查看原始值和阈值。黄色表示报警翻转。</p>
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-incomplete", action="store_true", help="Render the complete-pair subset")
    args = parser.parse_args()
    json_postfix = "_incomplete" if args.allow_incomplete else ""
    html_postfix = "_INCOMPLETE" if args.allow_incomplete else ""
    result = read_json(OUTPUT / f"paired_analysis{json_postfix}.json")
    (OUTPUT / f"QUESTION_PAIRS_ZH{html_postfix}.html").write_text(render(result), encoding="utf-8")
