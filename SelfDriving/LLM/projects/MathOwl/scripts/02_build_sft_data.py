from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tool_env_lib import calculator


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT_PATH = PROJECT_ROOT / "data" / "raw" / "spreadsheetqa" / "train.jsonl"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "sft" / "sft_data_preview.jsonl"
DEFAULT_FULL_BUILD_OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "sft" / "sft_data_full_build.jsonl"
FULL_BUILD_PROTOCOL_ONLY_POLICY = "keep_as_no_tool_exemplar"
SUPPORTED_TOOL_NAMES = {"calculator", "table_ops"}
ARITHMETIC_STEP_OPS = {
    "add": "+",
    "minus": "-",
    "subtract": "-",
    "multiply": "*",
    "divide": "/",
}
NUMBER_PATTERN = re.compile(r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)")
STEP_HEAD_PATTERN = re.compile(r"[A-Za-z_]+")
PERCENT_CONTEXT_PATTERN = re.compile(r"\b(percent|percentage|percentual)\b", re.IGNORECASE)
COMPARISON_PROGRAM_HEADS = {"greater", "less", "smaller", "equal"}
TABLE_PROGRAM_HEADS = {"table_average", "table_max", "table_min", "table_sum"}


@dataclass(frozen=True)
class ParsedNumber:
    raw_text: str
    value: float
    canonical_value: float
    decimals: int
    has_percent: bool


@dataclass(frozen=True)
class TraceCandidate:
    kind: str
    tool_call: dict[str, Any] | None
    observation: dict[str, Any] | None
    last_step_value: ParsedNumber | None
    percentage_context: bool


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build QuantOwl SFT rows from SpreadSheetQA under the frozen output "
            "protocol."
        )
    )
    parser.add_argument(
        "--build-mode",
        choices=("preview", "full-build"),
        default="preview",
        help="Whether to generate the preview subset or the conservative full-build dataset.",
    )
    parser.add_argument(
        "--input-path",
        type=Path,
        default=DEFAULT_INPUT_PATH,
        help="Input SpreadSheetQA JSONL path. Default: %(default)s",
    )
    parser.add_argument(
        "--output-path",
        type=Path,
        default=None,
        help="Output JSONL path. Default depends on --build-mode.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=256,
        help="Maximum number of samples to write. Use 0 or a negative value for all rows.",
    )
    parser.add_argument(
        "--dataset-name",
        default="spreadsheetqa",
        help="Dataset name recorded in preview metadata.",
    )
    parser.add_argument(
        "--split-name",
        default="train",
        help="Split name recorded in preview metadata.",
    )
    return parser


def stringify(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def read_jsonl(path: Path, limit: int) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(
            f"Input file not found: {path}\n"
            "Run `01_download_data.py --datasets spreadsheetqa` first."
        )

    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if limit > 0 and index >= limit:
                break
            rows.append(json.loads(line))
    return rows


def make_unique_headers(cells: list[str]) -> list[str]:
    headers: list[str] = []
    seen: Counter[str] = Counter()

    for index, cell in enumerate(cells):
        if cell:
            candidate = cell
        elif index == 0:
            candidate = "row_label"
        else:
            candidate = f"column_{index}"

        seen[candidate] += 1
        if seen[candidate] > 1:
            candidate = f"{candidate}_{seen[candidate]}"
        headers.append(candidate)
    return headers


def normalize_table(raw_table: Any) -> dict[str, Any]:
    if isinstance(raw_table, dict):
        return raw_table

    if not isinstance(raw_table, list) or not raw_table:
        return {"header": [], "rows": []}

    matrix: list[list[str]] = []
    max_width = 0
    for raw_row in raw_table:
        if isinstance(raw_row, list):
            row = [stringify(cell) for cell in raw_row]
        else:
            row = [stringify(raw_row)]
        max_width = max(max_width, len(row))
        matrix.append(row)

    padded = [row + [""] * (max_width - len(row)) for row in matrix]
    headers = make_unique_headers(padded[0])
    rows = [row[:max_width] for row in padded[1:]]
    return {"header": headers, "rows": rows}


def render_text_lines(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [text for text in (stringify(item) for item in value) if text]
    text = stringify(value)
    return [text] if text else []


def render_prompt(
    question: str,
    table_normalized: dict[str, Any],
    pre_text: list[str],
    post_text: list[str],
) -> str:
    parts = [
        "Follow the frozen QuantOwl protocol exactly:",
        "<think>...</think>",
        "<tool_call>...</tool_call>",
        "<observation>...</observation>",
        "The answer is X",
        "",
        "Table:",
        json.dumps(table_normalized, ensure_ascii=False),
    ]

    if pre_text:
        parts.extend(["", "Pre-text:"])
        parts.extend(f"- {item}" for item in pre_text)

    if post_text:
        parts.extend(["", "Post-text:"])
        parts.extend(f"- {item}" for item in post_text)

    parts.extend(["", f"Question: {question}"])
    return "\n".join(parts)


def to_number(value: float) -> int | float:
    if float(value).is_integer():
        return int(value)
    return float(value)


def extract_decimals(text: str) -> int:
    match = NUMBER_PATTERN.search(text)
    if not match:
        return 0
    token = match.group(0).lstrip("+-")
    if "." not in token:
        return 0
    return len(token.split(".", 1)[1])


def parse_number(value: Any) -> ParsedNumber | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return ParsedNumber(
            raw_text=str(value),
            value=float(value),
            canonical_value=float(value),
            decimals=0,
            has_percent=False,
        )
    if isinstance(value, float):
        text = format(value, "g")
        return ParsedNumber(
            raw_text=text,
            value=float(value),
            canonical_value=float(value),
            decimals=extract_decimals(text),
            has_percent=False,
        )
    if value is None:
        return None

    text = stringify(value)
    if not text or text.lower() == "none":
        return None

    percent = "%" in text
    negative_by_parentheses = "(" in text and ")" in text and not text.strip().startswith("-")
    cleaned = (
        text.replace(",", "")
        .replace("$", "")
        .replace("(", "")
        .replace(")", "")
        .replace("−", "-")
        .replace("%", "")
    )
    match = NUMBER_PATTERN.search(cleaned)
    if not match:
        return None

    numeric = float(match.group(0))
    if negative_by_parentheses and numeric > 0:
        numeric = -numeric
    canonical_value = numeric / 100.0 if percent else numeric
    return ParsedNumber(
        raw_text=text,
        value=float(numeric),
        canonical_value=float(canonical_value),
        decimals=extract_decimals(cleaned),
        has_percent=percent,
    )


def format_number(value: int | float) -> str:
    if isinstance(value, int):
        return str(value)
    return repr(float(value))


def resolve_step_argument(value: Any, prior_results: list[Any]) -> Any:
    if isinstance(value, str) and re.fullmatch(r"#\d+", value):
        index = int(value[1:])
        if 0 <= index < len(prior_results):
            return prior_results[index]
    return value


def extract_program_head(program: str) -> str | None:
    match = STEP_HEAD_PATTERN.match(program or "")
    if not match:
        return None
    return match.group(0).lower()


def extract_step_head(step_op: str) -> str | None:
    match = STEP_HEAD_PATTERN.match(step_op or "")
    if not match:
        return None
    return match.group(0).lower()


def arithmetic_op_from_step(step_op: str) -> str | None:
    step_head = extract_step_head(step_op)
    if step_head is None:
        return None
    return ARITHMETIC_STEP_OPS.get(step_head)


def has_percentage_context(question: str, program: str, last_step_value: ParsedNumber | None) -> bool:
    if "const_100" in (program or ""):
        return True
    if last_step_value and last_step_value.has_percent:
        return True
    return bool(PERCENT_CONTEXT_PATTERN.search(question or ""))


def target_tolerance(target: ParsedNumber) -> float:
    return (0.5 * (10 ** (-target.decimals))) + 1e-9


def best_target_diff(observation_value: int | float, target: ParsedNumber, percentage_context: bool) -> float:
    candidates = [float(observation_value)]
    if percentage_context or target.has_percent:
        candidates.append(float(observation_value) * 100.0)
    return min(abs(candidate - target.value) for candidate in candidates)


def target_matches(
    observation_value: int | float,
    target: ParsedNumber | None,
    percentage_context: bool,
) -> tuple[bool, float | None]:
    if target is None:
        return False, None
    diff = best_target_diff(observation_value=observation_value, target=target, percentage_context=percentage_context)
    return diff <= target_tolerance(target), diff


def build_calculator_trace(qa: dict[str, Any], question: str) -> TraceCandidate:
    steps = qa.get("steps") or []
    program = stringify(qa.get("program"))
    if not isinstance(steps, list) or not steps:
        return TraceCandidate(
            kind="no_steps",
            tool_call=None,
            observation=None,
            last_step_value=None,
            percentage_context=False,
        )

    prior_results: list[Any] = []
    for step in steps:
        parsed_result = parse_number(step.get("res"))
        prior_results.append(parsed_result.canonical_value if parsed_result is not None else None)

    last_step = steps[-1]
    last_step_value = parse_number(last_step.get("res"))
    program_head = extract_program_head(program)
    last_step_head = extract_step_head(stringify(last_step.get("op")))
    percentage_context = has_percentage_context(question=question, program=program, last_step_value=last_step_value)

    if program_head in TABLE_PROGRAM_HEADS or last_step_head in {"average", "max", "min", "sum"}:
        return TraceCandidate(
            kind="table_unmapped",
            tool_call=None,
            observation=None,
            last_step_value=last_step_value,
            percentage_context=percentage_context,
        )

    if program_head in COMPARISON_PROGRAM_HEADS or (last_step_head and last_step_head.startswith("compare")):
        return TraceCandidate(
            kind="comparison_unmapped",
            tool_call=None,
            observation=None,
            last_step_value=last_step_value,
            percentage_context=percentage_context,
        )

    operator_symbol = arithmetic_op_from_step(stringify(last_step.get("op")))
    if operator_symbol is None:
        return TraceCandidate(
            kind="unsupported_last_step",
            tool_call=None,
            observation=None,
            last_step_value=last_step_value,
            percentage_context=percentage_context,
        )

    arg1 = resolve_step_argument(last_step.get("arg1"), prior_results)
    arg2 = resolve_step_argument(last_step.get("arg2"), prior_results)
    left = parse_number(arg1)
    right = parse_number(arg2)
    if left is None or right is None:
        return TraceCandidate(
            kind="non_numeric_operands",
            tool_call=None,
            observation=None,
            last_step_value=last_step_value,
            percentage_context=percentage_context,
        )

    expr = f"{format_number(to_number(left.canonical_value))} {operator_symbol} {format_number(to_number(right.canonical_value))}"
    observation = calculator(expr)
    if observation.get("error"):
        return TraceCandidate(
            kind="calculator_error",
            tool_call=None,
            observation=None,
            last_step_value=last_step_value,
            percentage_context=percentage_context,
        )

    tool_call = {"name": "calculator", "args": {"expr": expr}}
    return TraceCandidate(
        kind="calculator_candidate",
        tool_call=tool_call,
        observation=observation,
        last_step_value=last_step_value,
        percentage_context=percentage_context,
    )


def build_think(program: str, mapping_status: str) -> str:
    if mapping_status == "calculator_from_steps":
        return "Read the table and text, then use the calculator for the annotated final numeric operation."
    if program:
        return (
            "Read the table and text, keep the frozen protocol, and answer directly because "
            "this preview row does not yet have a runnable frozen-tool trace."
        )
    return "Read the table and text carefully, then answer under the frozen protocol."


def build_protocol_response(
    think: str,
    tool_call: dict[str, Any] | None,
    observation: dict[str, Any] | None,
    answer: str,
) -> str:
    tool_payload = json.dumps(tool_call, ensure_ascii=False) if tool_call else ""
    observation_payload = json.dumps(observation, ensure_ascii=False) if observation else ""
    return (
        f"<think>{think}</think>\n"
        f"<tool_call>{tool_payload}</tool_call>\n"
        f"<observation>{observation_payload}</observation>\n"
        f"The answer is {answer}"
    )


def extract_tag_content(text: str, tag_name: str) -> str | None:
    match = re.search(rf"<{tag_name}>(.*?)</{tag_name}>", text, flags=re.DOTALL)
    if not match:
        return None
    return match.group(1)


def validate_protocol(response: str) -> tuple[bool, list[str]]:
    errors: list[str] = []

    for tag in ("think", "tool_call", "observation"):
        content = extract_tag_content(response, tag)
        if content is None:
            errors.append(f"Missing <{tag}> tag.")

    if not response.splitlines() or not response.splitlines()[-1].startswith("The answer is "):
        errors.append("Missing final answer anchor.")

    tool_payload = extract_tag_content(response, "tool_call")
    if tool_payload is not None and tool_payload.strip():
        try:
            tool_call = json.loads(tool_payload)
        except json.JSONDecodeError as exc:
            errors.append(f"tool_call is not valid JSON: {exc}")
        else:
            tool_name = tool_call.get("name")
            if tool_name not in SUPPORTED_TOOL_NAMES:
                errors.append(f"Unsupported tool name: {tool_name}")

    return not errors, errors


def build_preview_row(raw_row: dict[str, Any], dataset_name: str, split_name: str) -> dict[str, Any]:
    qa = raw_row.get("qa") or {}
    question = stringify(qa.get("question"))
    answer = stringify(qa.get("answer"))
    program = stringify(qa.get("program"))
    steps = qa.get("steps") if isinstance(qa.get("steps"), list) else []
    pre_text = render_text_lines(raw_row.get("pre_text"))
    post_text = render_text_lines(raw_row.get("post_text"))
    table_raw = raw_row.get("table")
    table_normalized = normalize_table(table_raw)

    trace_candidate = build_calculator_trace(qa=qa, question=question)
    answer_value = parse_number(answer)
    percentage_context = trace_candidate.percentage_context or bool(answer_value and answer_value.has_percent)

    observation_value = None
    if trace_candidate.observation is not None:
        candidate_value = trace_candidate.observation.get("value")
        if isinstance(candidate_value, (int, float)):
            observation_value = candidate_value

    accept_calculator_trace = False
    if trace_candidate.kind == "calculator_candidate" and observation_value is not None:
        step_ok, _ = target_matches(
            observation_value=observation_value,
            target=trace_candidate.last_step_value,
            percentage_context=percentage_context,
        )
        answer_ok, _ = target_matches(
            observation_value=observation_value,
            target=answer_value,
            percentage_context=percentage_context,
        )
        accept_calculator_trace = step_ok and answer_ok

    if accept_calculator_trace:
        tool_call = trace_candidate.tool_call
        observation = trace_candidate.observation
        mapping_status = "calculator_from_steps"
    else:
        tool_call = None
        observation = None
        mapping_status = "protocol_only"

    think = build_think(program=program, mapping_status=mapping_status)
    response = build_protocol_response(
        think=think,
        tool_call=tool_call,
        observation=observation,
        answer=answer,
    )
    protocol_valid, protocol_errors = validate_protocol(response)

    return {
        "sample_id": raw_row.get("id"),
        "source_dataset": dataset_name,
        "source_split": split_name,
        "table": table_raw,
        "table_normalized": table_normalized,
        "pre_text": pre_text,
        "post_text": post_text,
        "question": question,
        "answer": answer,
        "program": program or None,
        "steps": steps or None,
        "mapping_status": mapping_status,
        "tool_call": tool_call,
        "observation": observation,
        "prompt": render_prompt(
            question=question,
            table_normalized=table_normalized,
            pre_text=pre_text,
            post_text=post_text,
        ),
        "response": response,
        "protocol_valid": protocol_valid,
        "protocol_errors": protocol_errors,
    }


def write_jsonl(rows: list[dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False))
            handle.write("\n")


def resolve_output_path(build_mode: str, output_path: Path | None) -> Path:
    if output_path is not None:
        return output_path
    if build_mode == "full-build":
        return DEFAULT_FULL_BUILD_OUTPUT_PATH
    return DEFAULT_OUTPUT_PATH


def apply_full_build_policy(rows: list[dict[str, Any]], build_mode: str) -> tuple[list[dict[str, Any]], dict[str, int | str]]:
    if build_mode != "full-build":
        return rows, {"kept_protocol_only": 0, "policy": "preview_mode"}

    if FULL_BUILD_PROTOCOL_ONLY_POLICY != "keep_as_no_tool_exemplar":
        raise SystemExit(f"Unsupported full-build protocol_only policy: {FULL_BUILD_PROTOCOL_ONLY_POLICY}")

    kept_protocol_only = sum(1 for row in rows if row["mapping_status"] == "protocol_only")
    return rows, {"kept_protocol_only": kept_protocol_only, "policy": FULL_BUILD_PROTOCOL_ONLY_POLICY}


def main() -> int:
    args = build_parser().parse_args()
    input_rows = read_jsonl(path=args.input_path, limit=args.limit)

    preview_rows = [
        build_preview_row(raw_row=row, dataset_name=args.dataset_name, split_name=args.split_name)
        for row in input_rows
    ]
    output_rows, policy_summary = apply_full_build_policy(preview_rows, build_mode=args.build_mode)
    output_path = resolve_output_path(build_mode=args.build_mode, output_path=args.output_path)
    write_jsonl(output_rows, output_path)

    mapping_counter = Counter(row["mapping_status"] for row in output_rows)
    valid_count = sum(1 for row in output_rows if row["protocol_valid"])
    print(f"Build mode: {args.build_mode}")
    print(f"Input rows: {len(input_rows)}")
    print(f"Output rows: {len(output_rows)}")
    print(f"Protocol-valid rows: {valid_count}/{len(output_rows)}")
    print("Mapping status:")
    for status, count in sorted(mapping_counter.items()):
        print(f"  - {status}: {count}")
    if args.build_mode == "full-build":
        print(f"Full-build protocol_only policy: {policy_summary['policy']}")
        print(f"Kept protocol_only rows: {policy_summary['kept_protocol_only']}")
    print(f"Saved output: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
