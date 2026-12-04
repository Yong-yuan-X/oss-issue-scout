from __future__ import annotations

import json
from dataclasses import dataclass

from . import scoring_presets
from .github_api import Issue


@dataclass(frozen=True)
class ScoredIssue:
    issue: Issue
    score: int
    reasons: tuple[str, ...]
    warnings: tuple[str, ...]


def in_range(value: int, minimum: int, maximum: int | None) -> bool:
    return minimum <= value and (maximum is None or value <= maximum)


def _rule_field(rule: object, key: str) -> object:
    """Read a rule attribute whether the rule is a dataclass or a plain dict."""
    if isinstance(rule, dict):
        return rule[key]
    return getattr(rule, key)


def score_issue(issue: Issue, preset: dict | None = None) -> ScoredIssue:
    score = 50
    reasons: list[str] = []
    warnings: list[str] = []

    if preset is None:
        preset = scoring_presets.default

    for factor_name, rules in preset.items():
        if factor_name == "special_rules":
            continue

        value = getattr(issue, factor_name)

        for rule in rules:
            if in_range(value, _rule_field(rule, "minimum"), _rule_field(rule, "maximum")):
                score += _rule_field(rule, "score_delta")

                if _rule_field(rule, "rule_type") == "reason":
                    reasons.append(_rule_field(rule, "message"))
                elif _rule_field(rule, "rule_type") == "warning":
                    warnings.append(_rule_field(rule, "message"))

    for rule in preset["special_rules"]:
        if (
            _rule_field(rule, "labels_any").intersection(issue.labels)
            and issue.repo_beginner_issue_count >= _rule_field(rule, "repo_beginner_issue_count_min")
        ):
            score += _rule_field(rule, "score_delta")

            if _rule_field(rule, "rule_type") == "reason":
                reasons.append(_rule_field(rule, "message"))
            elif _rule_field(rule, "rule_type") == "warning":
                warnings.append(_rule_field(rule, "message"))

    return ScoredIssue(
        issue=issue,
        score=max(score, 0),
        reasons=tuple(reasons),
        warnings=tuple(warnings),
    )

def score_issues(issues: list[Issue], preset: str | dict | None = None) -> list[ScoredIssue]:
    if preset is None:
        preset_obj = scoring_presets.default
    elif isinstance(preset, str):
        preset_map = {
            "default": scoring_presets.default,
            "junior": scoring_presets.junior,
            "intermediate": scoring_presets.intermediate,
            "senior": scoring_presets.senior,
        }

        try:
            preset_obj = preset_map[preset]
        except KeyError as exc:
            raise ValueError(f"unknown preset: {preset}") from exc
    else:
        preset_obj = preset

    return sorted(
        (score_issue(issue, preset=preset_obj) for issue in issues),
        key=lambda scored: scored.score,
        reverse=True,
    )


def load_preset(path: str) -> dict:
    """Load and validate a custom preset from a JSON file.

    The file must contain exactly the sections that the scorer understands:
    ``stars``, ``updated_days``, ``repo_last_issue_updated_days``,
    ``comments`` and ``special_rules``. Each rule needs the same fields as the
    built-in ones (``minimum``, ``maximum``, ``score_delta``, ``message``,
    ``rule_type``), and each special rule needs ``labels_any`` and
    ``repo_beginner_issue_count_min``.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            preset = json.load(handle)
    except (OSError, ValueError) as error:
        raise ValueError(f"could not read preset from {path!r}: {error}") from error

    required_sections = {
        "stars",
        "updated_days",
        "repo_last_issue_updated_days",
        "comments",
        "special_rules",
    }
    allowed_sections = required_sections | {
        "has_open_pr",
        "repo_beginner_issue_count",
    }
    unknown = set(preset) - allowed_sections
    if unknown:
        raise ValueError(f"custom preset has unknown sections: {sorted(unknown)}")
    missing = required_sections - set(preset)
    if missing:
        raise ValueError(f"custom preset is missing sections: {sorted(missing)}")

    rule_sections = (
        "stars",
        "updated_days",
        "repo_last_issue_updated_days",
        "comments",
        "has_open_pr",
        "repo_beginner_issue_count",
    )
    rule_keys = ("minimum", "maximum", "score_delta", "message", "rule_type")
    valid_rule_types = {"reason", "warning"}
    for section in rule_sections:
        for index, rule in enumerate(preset.get(section, [])):
            if not isinstance(rule, dict):
                raise TypeError(f"rule {index} in '{section}' must be an object")
            for key in rule_keys:
                if key not in rule:
                    raise ValueError(f"rule in '{section}' is missing key {key!r}")
            rule_type = rule["rule_type"]
            if not isinstance(rule_type, str) or rule_type not in valid_rule_types:
                raise ValueError(
                    f"rule in '{section}' has invalid rule_type "
                    f"{rule_type!r} (expected 'reason' or 'warning')"
                )

    special_rule_keys = ("labels_any", "repo_beginner_issue_count_min", "score_delta", "message", "rule_type")
    for index, rule in enumerate(preset.get("special_rules", [])):
        if not isinstance(rule, dict):
            raise TypeError(f"special rule {index} must be an object")
        for key in special_rule_keys:
            if key not in rule:
                raise ValueError(f"special rule {index} is missing key {key!r}")
        rule_type = rule["rule_type"]
        if not isinstance(rule_type, str) or rule_type not in valid_rule_types:
            raise ValueError(
                f"special rule {index} has invalid rule_type "
                f"{rule_type!r} (expected 'reason' or 'warning')"
            )
        # JSON arrays are converted to sets so the scorer can use set operations.
        labels = rule.get("labels_any")
        if isinstance(labels, list):
            rule["labels_any"] = set(labels)

    return preset
