"""Render verified SR−R comparisons as a standalone question table."""
import argparse
from collections import defaultdict
from urllib.parse import quote

from audit_html import detector_cell, e, items, table
from controls import read_json, require
from sr_control import OUTPUT


ANALYSIS = OUTPUT / "live_analysis"
DETECTOR_LABELS = {
    "fast_gpt2": "Fast-GPT2", "desklib": "Desklib", "roberta": "RoBERTa",
    "superannotate": "SuperAnnotate", "radar": "RADAR", "mage": "MAGE",
}
TIMING = {"same_batch": "同期", "cross_batch": "跨批次", "both_recovered_same_batch": "两臂同次补齐"}
DISPOSITION = {"plan_used": "有效规划", "invalid_plan_fallback": "无效规划回退"}


def stage_link(path):
    return quote("../../../../" + path, safe="/")


def answer_line(row):
    judgment = row["judgment"]
    return (
        f"<tr><td>{e(row['model'])}<br>{e(row['seed'])}</td>"
        f"<td>{e(row['arm'])} · {e(row['label'])}</td>"
        f"<td>{items(judgment['correct'])}</td><td>{items(judgment['partial'])}</td>"
        f"<td>{items(judgment['omitted'])}</td><td>{items(judgment['errors'])}</td>"
        f"<td>{items(judgment['uncertain'])}</td>"
        f"<td><details><summary>查看正文</summary><p>{e(row['text'])}</p>"
        f"<a href='{stage_link(row['stage_path'])}'>Writer 记录</a></details></td></tr>"
    )


def pair_line(row, meta):
    quality = row["quality"]
    timing, disposition = row["timing_group"], row["disposition"]
    plan = f"<a href='{stage_link(meta['planner']['stage_path'])}'>{e(DISPOSITION[disposition])}</a>"
    values = "".join(detector_cell(row["detectors"][d]) for d in DETECTOR_LABELS) if row["detectors"] else (
        f"<td colspan='{len(DETECTOR_LABELS)}'>本对缺少可评分视图</td>")
    return (
        f"<tr><td>{e(row['model'])}<br>{e(row['seed'])}</td>"
        f"<td>{e(TIMING.get(timing, timing))}<br>{plan}</td>"
        f"<td>{items(quality['added'])}</td><td>{items(quality['lost'])}</td>"
        f"<td>{len(quality['errors_before'])} → {len(quality['errors_after'])}</td>{values}</tr>"
    )


def section(q, answers, pairs, meta):
    number = e(q["number"])
    answer_head = ("生成器 / seed", "臂别 · 盲评号", "正确", "部分", "遗漏", "错误", "待核实", "正文")
    pair_head = ("生成器 / seed", "批次和规划", "新增", "失去", "错误数", *DETECTOR_LABELS.values())
    facts = "".join(f"<li><b>{e(f['id'])}</b>（{'关键' if f['kind'] == 'core' else '补充'}） "
                    f"{e(f['claim'])}</li>" for f in q["facts"])
    note = q.get("note") or ""
    if isinstance(note, list):
        note = " ".join(note)
    note = f"<p>{e(note)}</p>" if note else ""
    return (
        f"<section id='q{number}'><details><summary><strong>{number} · {e(q['question'])}</strong>"
        f" <span>{e(q['qid'])} · {len(pairs)} 对</span></summary>"
        f"<p><b>参考答案</b> {e(q['reference'])}</p>{note}<ul>{facts}</ul>"
        f"<h3>R → SR</h3>{table(pair_head, (pair_line(p, meta[p['qid'], p['model'], p['seed']]) for p in pairs))}"
        f"<h3>盲评与初稿</h3>{table(answer_head, map(answer_line, answers))}</details></section>"
    )


def render(result):
    by_answers, by_pairs = defaultdict(list), defaultdict(list)
    for row in result["answers"]:
        by_answers[row["number"]].append(row)
    for row in result["pairs"]:
        by_pairs[row["number"]].append(row)
    meta = {(r["qid"], r["model"], r["seed"]): r for r in result["generation"]["pairs"]}
    qids = {q["number"] for q in result["questions"]}
    require(set(by_answers) == set(by_pairs) == qids, "Missing question data")
    require(all(len(by_answers[n]) == 2 * len(by_pairs[n]) for n in qids), "Incomplete pair/answer linkage")
    nav = " ".join(f"<a href='#q{e(q['number'])}'>{e(q['number'])}</a>" for q in result["questions"])
    sections = "".join(section(q, by_answers[q["number"]], by_pairs[q["number"]], meta)
                       for q in result["questions"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LFRQA SR−R 逐题配对</title>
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
<h1>LFRQA SR−R 逐题配对</h1>
<p>展开题号可查原要点、两份初稿、规划记录及六个检测器的分数和报警。Δ 是 SR 减去 R。分数越高越偏向 AI，悬停查看原始分数和冻结阈值。黄色表示报警翻转。</p>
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
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    postfix = "_incomplete" if args.allow_incomplete else ""
    result = read_json(ANALYSIS / f"paired_analysis{postfix}.json")
    (ANALYSIS / f"QUESTION_PAIRS_ZH{postfix.upper()}.html").write_text(render(result), encoding="utf-8")
