"""Reproduce the paper's affordability table from all listings, including query-only rows."""
import csv
from collections import defaultdict

from common import ROOT
from settings import BUDGETS, FEES


# Match prepare.py and sensitivity.py. Missing total floors share the same blank CSV value.
SIMILAR_KEY = ('group', 'rooms', 'area_m2', 'rent', 'floor_band', 'floors_total')


def representatives(rows):
    """Map each source row to the first source row in its attribute combination."""
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row[k] for k in SIMILAR_KEY)].append(row)
    out = {}
    for group in grouped.values():
        first = min(int(row['source_row']) for row in group)
        for row in group:
            if (row['same_attributes'] in ('True', '1')) != (len(group) > 1):
                raise ValueError('相似挂牌标记与分组口径不一致')
            out[int(row['source_row'])] = first
    if len(out) != len(rows):
        raise ValueError('原表行号不唯一')
    return out


def comparison(rows):
    """Hold budget, fees and splitting rules fixed. Leave the fitting data unchanged."""
    mapping = representatives(rows)
    kept = [r for r in rows if mapping[int(r['source_row'])] == int(r['source_row'])]
    for full, reduced in zip(scenarios(rows), scenarios(kept)):
        change = (reduced['affordable'] / reduced['listings']
                  - full['affordable'] / full['listings']) * 100
        yield {
            **full,
            'kept_listings': reduced['listings'],
            'kept_affordable': reduced['affordable'],
            'kept_at_limit': reduced['at_limit'],
            'kept_affordable_pct': reduced['affordable_pct'],
            'change_pp': round(change, 2),
        }


def scenarios(rows):
    for limit in BUDGETS:
        for extra in FEES:
            for rooms in (1, 2):
                rents = [int(row['rent']) for row in rows if int(row['rooms']) == rooms]
                ceiling = (limit - extra) * rooms
                eligible = sum(rent <= ceiling for rent in rents)
                yield {
                    'monthly_budget': limit,
                    'extra_per_person': extra,
                    'rooms': rooms,
                    'whole_rent_limit': ceiling,
                    'listings': len(rents),
                    'affordable': eligible,
                    'at_limit': rents.count(ceiling),
                    'affordable_pct': round(100 * eligible / len(rents), 2),
                }


def write_csv(filename, results):
    output = ROOT / 'report/tables' / filename
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('w', encoding='utf-8-sig', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=results[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


def main():
    with (ROOT / 'data/processed/listings.csv').open(encoding='utf-8-sig', newline='') as source:
        rows = list(csv.DictReader(source))
    write_csv('budget_scenarios.csv', list(scenarios(rows)))
    write_csv('budget_similarity.csv', list(comparison(rows)))


if __name__ == '__main__':
    main()
