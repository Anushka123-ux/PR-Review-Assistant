import sys
from pathlib import Path

# Ensure backend root is always in sys.path
backend_root = Path(__file__).resolve().parent.parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

from typing import Any, Dict, List
from app.models import AffectedModule, ChangedFileItem
from app.services.llm_runtime import MAX_DIFF_CHARS, truncate


MODULE_COLORS = ["#F9B17A", "#676F9D", "#A5B4FC", "#34D399", "#F472B6", "#38BDF8"]


def analyze_affected_modules(files: List[Dict[str, Any]]) -> List[AffectedModule]:
    """
    Groups changed files by their top-level or second-level directory to produce
    the Affected Modules distribution chart.
    """
    if not files:
        return [AffectedModule(name="root", percentage=100, filesCount=0, color="#F9B17A")]

    module_counts: Dict[str, int] = {}
    total_files = len(files)

    for f in files:
        filename = f.get("filename", "")
        parts = filename.split("/")
        if len(parts) > 1:
            # e.g., "src/auth" or "backend/app"
            if len(parts) >= 3 and parts[0] in ["src", "packages", "apps", "lib", "app"]:
                module_name = f"{parts[0]}/{parts[1]}"
            else:
                module_name = parts[0]
        else:
            module_name = "root / config"

        module_counts[module_name] = module_counts.get(module_name, 0) + 1

    # Sort by count descending
    sorted_modules = sorted(module_counts.items(), key=lambda x: x[1], reverse=True)

    # Take top 5, group rest into "other" if many
    top_modules = sorted_modules[:5]
    other_count = sum(count for _, count in sorted_modules[5:])

    shares: Dict[str, float] = {
        name: (count / total_files) * 100 for name, count in top_modules
    }
    if other_count > 0:
        shares["other"] = (other_count / total_files) * 100

    # Largest-remainder rounding: every displayed value is an integer and the
    # final total is exactly 100 without dumping the remainder into one module.
    floors = {name: int(value) for name, value in shares.items()}
    remainder = 100 - sum(floors.values())
    ranked = sorted(shares, key=lambda name: shares[name] - floors[name], reverse=True)
    for name in ranked[:max(0, remainder)]:
        floors[name] += 1

    result: List[AffectedModule] = []
    for idx, (name, count) in enumerate(top_modules):
        result.append(
            AffectedModule(
                name=name,
                percentage=floors[name],
                filesCount=count,
                color=MODULE_COLORS[idx % len(MODULE_COLORS)],
            )
        )

    if other_count > 0:
        result.append(
            AffectedModule(
                name="other",
                percentage=floors["other"],
                filesCount=other_count,
                color="#64748B",
            )
        )

    return result


def extract_changed_files(files: List[Dict[str, Any]]) -> List[ChangedFileItem]:
    """
    Extracts structured changed file metadata and diff patches for the dashboard diff viewer.
    """
    changed = []
    for f in files:
        changed.append(
            ChangedFileItem(
                filename=f.get("filename", "unknown"),
                status=f.get("status", "modified"),
                additions=f.get("additions", 0),
                deletions=f.get("deletions", 0),
                patch=f.get("patch", "") or "",
            )
        )
    return changed


def prepare_diff_context(files: List[Dict[str, Any]], max_chars: int = MAX_DIFF_CHARS) -> str:
    """
    Prepare a bounded diff for LLM prompts.

    One very large patch cannot consume the whole budget; remaining files are
    represented by a short truncation marker instead of being silently dropped.
    """
    diff_chunks: List[str] = []
    current_length = 0
    per_file_patch_chars = max(1200, max_chars // 4)

    for index, f in enumerate(files):
        filename = f.get("filename", "")
        status = f.get("status", "modified")
        additions = f.get("additions", 0)
        deletions = f.get("deletions", 0)
        patch = truncate(f.get("patch", ""), per_file_patch_chars)

        header = f"=== File: {filename} ({status}, +{additions}/-{deletions}) ===\n"
        chunk = header + (patch if patch.strip() else "[No raw text patch available]") + "\n\n"

        remaining = max_chars - current_length
        if remaining <= 0:
            break

        if len(chunk) > remaining:
            skipped = len(files) - index - 1
            skipped_marker = (
                f"... [{skipped} additional file diff(s) omitted to stay within token budget]"
                if skipped > 0 else ""
            )
            truncate_marker = "\n... [patch truncated]\n\n"
            marker_length = len(truncate_marker) + len(skipped_marker)
            if remaining <= marker_length + 20:
                diff_chunks.append(chunk[:remaining])
            else:
                diff_chunks.append(
                    chunk[:remaining - marker_length] + truncate_marker + skipped_marker
                )
            current_length = max_chars
            break

        diff_chunks.append(chunk)
        current_length += len(chunk)

    return "".join(diff_chunks)
