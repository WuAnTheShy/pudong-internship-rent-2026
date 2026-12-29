"""Recreate supplemental modeling tables and figures in dependency order."""
from __future__ import annotations

import budget_scenarios
import cross_validation
import diagnostics
import logistic_analysis
import model_comparison
import model_figures
import sensitivity
import sources
import decision_analysis


def main() -> None:
    for stage in (sources, budget_scenarios, diagnostics, cross_validation, logistic_analysis, model_comparison,
                  sensitivity, decision_analysis, model_figures):
        print(f'\n[{stage.__name__}]', flush=True)
        stage.main()


if __name__ == '__main__':
    main()
